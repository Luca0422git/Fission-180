# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE dialog by dialog, in real FreeCAD without a window (run by
Fission180Tests/unit/test_manufacture_depth_freecad.py): every operation with the options a
person with a small router or mill sets, each toolpath simulated and compared with the part
column by column: nothing cut into the part, no rapid move through material. Prints "depth
check BAD <what>" for every failed check and "depth check done <n>".
FISSION180_DEPTH_FILTER=open,sketch,... runs only those groups."""

import os
import traceback

import FreeCAD as App

from Fission180Tests.headless.manufacture_hunt_check import faces, make_doc, simulate

V = App.Vector
_count = [0]
_bad = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        _bad[0] += 1
    print(
        "depth check %s %s%s"
        % ("ok" if ok else "BAD", what, (" (%s)" % (detail,)) if not ok and detail != "" else ""),
        flush=True,
    )


def main():
    chosen = [w for w in os.environ.get("FISSION180_DEPTH_FILTER", "").split(",") if w]
    for name, check in GROUPS:
        if chosen and name not in chosen:
            continue
        try:
            check()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s raised %s" % (name, exc))
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
    print("depth check done %d" % _count[0], flush=True)


# -- helpers ------------------------------------------------------------------------------------
def bracket():
    """80 x 60 x 12: a pocket 30 x 20 x 6, a step 40 x 8 x 4 open at the back, a 16 mm through
    hole and a 12 mm blind one."""
    import Part

    s = Part.makeBox(80, 60, 12)
    s = s.cut(Part.makeBox(30, 20, 6, V(8, 8, 6)))
    s = s.cut(Part.makeCylinder(8, 12, V(60, 42, 0)))
    s = s.cut(Part.makeCylinder(6, 7, V(60, 15, 5)))
    s = s.cut(Part.makeBox(40, 8, 4, V(0, 52, 8)))
    return s.removeSplitter()


def flat_at(shape, z):
    return faces(shape, lambda f: abs(f.BoundBox.ZMin - z) < 1e-6 and f.BoundBox.ZLength < 1e-6)


def edges_at(shape, z, inside=None):
    return [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, 1)
        if abs(e.BoundBox.ZMin - z) < 1e-6
        and e.BoundBox.ZLength < 1e-6
        and (inside is None or inside.isInside(e.BoundBox.Center))
    ]


def removed_in(play, shape, bottom, area, side=3.0):
    """How much of the material over `area` (x0, y0, x1, y1 on the part) down to `bottom` is
    still there, mm3 (the stock: `side` round the part)."""
    import numpy

    stock = play.stock
    heights = numpy.array(stock.heights).reshape(stock.ny, stock.nx)
    cell = stock.cell
    x0, y0, x1, y1 = [int(round((c + side) / cell)) for c in area]
    top = shape.BoundBox.ZMax + 1.0
    want = stock.box[5] - (top - bottom)
    return float((heights[y0:y1, x0:x1] - want).clip(0).sum() * cell * cell)


def cut(cam, setup, kind, refs, options, what, gouge=0.02):
    """Make the operation, simulate it, check it against part and stock; (op, statistics,
    playback, comparison) or None when it was not made."""
    op = cam.add_operation(setup, kind, refs, options)
    errors = cam.generate([op])
    if errors:
        _print(False, what + ": made", errors)
        return None
    stats, play, compared = simulate(cam, setup, [op])
    _print(stats["collisions"] == 0, what + ": no rapid move through material", play.collisions[:2])
    gouges = compared["gouges"]
    _print(
        gouges["cells"] == 0 or gouges["deepest_mm"] <= gouge,
        what + ": nothing cut into the part",
        gouges,
    )
    return op, stats, play, compared


def radii(cam, op, centre, tool):
    """The radius each circle of the toolpath round `centre` leaves (its own + the tool's)."""
    from math import hypot

    out = set()
    for seg in cam.segments(op):
        for x, y, _z in seg.get("points") or [seg["to"]]:
            out.add(round(hypot(x - centre[0], y - centre[1]) + tool / 2.0, 3))
    return sorted(out)


# -- floors open on a side, rims, stock to leave -------------------------------------------------
def check_open():
    """Before: 2D Contour on a step's floor ran round its outside, through the wall behind it
    (4 mm deep); 2D Adaptive and 2D Pocket (by its edges) made nothing of a step; 2D Pocket left
    its corners; a contour picked at a pocket's rim went round the outside of the rim; Bore and
    Circular with Stock to Leave cut that much INTO the wall."""
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    shape = bracket()
    doc, body = make_doc(shape, "DepthOpen")
    shape = body.Shape
    setup = cam.create_setup(doc, {"stock": {"side": 3, "top": 1, "bottom": 0}})
    mill, small = core.make_tool("flat", 6), core.make_tool("flat", 3)
    step = [(body, f) for f in flat_at(shape, 8)]
    step_edges = [(body, e) for e in edges_at(shape, 8)]
    pocket = App.BoundBox(7.9, 7.9, -1, 38.1, 28.1, 99)
    rim = [(body, e) for e in edges_at(shape, 12, pocket)]
    _print(len(step) == 1 and len(step_edges) == 4 and len(rim) == 4, "picks", (step_edges, rim))
    area = (0.5, 52.5, 36.5, 59.5)  # (the corner the round tool leaves is not in it)
    deep = {"heights": {"bottom": {"from": "selection", "offset": -6.0}}}
    steps = {"multiple_depths": True, "stepdown": 2.0}
    for kind in ("pocket2d", "adaptive2d"):
        for refs, how in ((step, "its floor"), (step_edges, "its edges")):
            made = cut(
                cam,
                setup,
                kind,
                refs,
                {"tool": mill, "passes": {"stock_to_leave": False}},
                "%s of a step open at the side, by %s" % (kind, how),
            )
            if made:
                left = removed_in(made[2], shape, 8, area)
                _print(left < 1.0, "%s: the step is clean to its open side" % kind, left)
        made = cut(
            cam,
            setup,
            kind,
            rim,
            dict(deep, tool=mill, passes=dict(steps, stock_to_leave=False)),
            "%s of a pocket picked at its rim" % kind,
        )
        if made:
            left = removed_in(made[2], shape, 6, (12, 12, 34, 24))
            _print(left < 1.0, "%s: the pocket is empty" % kind, left)
    for refs, how in ((step, "floor"), (step_edges, "edges")):
        made = cut(
            cam,
            setup,
            "contour2d",
            refs,
            {"tool": mill, "passes": steps},
            "2D Contour of a step open at the side, by its " + how,
        )
        if made:
            wall = removed_in(made[2], shape, 8, (0.5, 52.3, 39.0, 53.5))
            _print(wall < 1.0, "2D Contour: along the step's wall", wall)
    made = cut(
        cam,
        setup,
        "contour2d",
        rim,
        dict(deep, tool=small, passes=steps),
        "2D Contour of a pocket picked at its rim",
    )
    if made:
        wall = removed_in(made[2], shape, 6, (12, 8.3, 34, 9.5))
        _print(wall < 1.0, "2D Contour: along the pocket's wall", wall)
    # Bore and Circular: the wall keeps the Stock to Leave, nothing stands in the middle
    holes = [(body, f) for f in faces(shape, lambda f: type(f.Surface).__name__ == "Cylinder")]
    for kind in ("bore", "circular"):
        for stock in (0.0, 0.5):
            made = cut(
                cam,
                setup,
                kind,
                holes,
                {
                    "tool": mill,
                    "passes": {"stock_to_leave": stock > 0, "radial_stock": stock, "pitch": 2},
                },
                "%s with %.1f mm of stock to leave" % (kind, stock),
            )
            if made is None:
                continue
            found = max(r for r in radii(cam, made[0], (20.0, 12.0), 6.0) if r < 9.0)
            _print(
                abs(found - (8.0 - stock)) < 0.01,
                "%s: the 16 mm hole is cut to %.1f mm" % (kind, 2 * (8.0 - stock)),
                2 * found,
            )
            left = removed_in(made[2], shape, 0, (57, 39, 63, 45))
            _print(left < 1.0, "%s: no pin is left in the middle" % kind, left)


GROUPS = (("open", check_open),)
