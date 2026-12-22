# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design Advice's readings on a real moulded part against values worked out by hand (bug
hunt round 2, 2026-12-18; PLASTIC > INSPECT > Design Advice, fission180/plastic_advice.py
measure_shape), in real FreeCAD without a window. Run by
Fission180Tests/unit/test_advice_readings_freecad.py. Prints "advice readings OK|BAD <what>",
"advice readings time <seconds>" (not checked: a timed test fails on a busy machine) and
"advice readings done <n>".

The part: an open box 80 x 60 x 25 with 2 mm walls and floor; on the floor a boss (outer
diameter 7, a 3 mm hole through it and the floor: its wall 2 mm), a rib 30 x 1.2 x 10, a pad
10 x 10 x 4 (the floor 6 mm thick there) and a wedge 10 long whose two slanted faces meet
at 30 degrees at its top edge. The rule: Thickness 2, range 1.5 - 3, variation 25 %.

By hand: the walls, the floor and the boss read 2 (no issue); the rib 1.2 (too thin); the
floor under the pad 6 (too thick, and more than 25 % from 2); the wedge's top edge is the one
knife edge, 30 degrees in the material (sharper than 2 atan(1/2) = 53.13); its foot and its
ends (concave, 90 degrees) and the box's own edges are not. The same part in inches (the
rule's 0.0787 in): the same readings in mm.
"""

import math
import time

DONE = []
TOL = 1e-3  # mm: the readings are snapped onto the exact faces


def _print(ok, what):
    DONE.append(ok)
    print("advice readings %s %s" % ("OK" if ok else "BAD", what), flush=True)


def part():
    import FreeCAD as App
    import Part

    V = App.Vector
    box = Part.makeBox(80, 60, 25).cut(Part.makeBox(76, 56, 25, V(2, 2, 2)))
    boss = Part.makeCylinder(3.5, 10, V(20, 20, 2))
    rib = Part.makeBox(30, 1.2, 10, V(40, 30, 2))
    pad = Part.makeBox(10, 10, 4, V(8, 40, 2))
    half = 2.0
    height = half / math.tan(math.radians(15.0))  # apex 30 degrees
    tri = Part.makePolygon([V(10, 10, 2), V(10, 14, 2), V(10, 12, 2 + height), V(10, 10, 2)])
    wedge = Part.Face(tri).extrude(V(10, 0, 0))
    shape = box.fuse([boss, rib, pad, wedge]).removeSplitter()
    shape = shape.cut(Part.makeCylinder(1.5, 20, V(20, 20, -5))).removeSplitter()
    solids = shape.Solids
    return solids[0] if len(solids) == 1 else shape


def rule(units="mm"):
    from fission180 import plastic_core as core

    scale = 1.0 if units == "mm" else 1.0 / 25.4
    return core.evaluated(
        core.make_rule(
            "Hunt",
            units=units,
            thickness=2.0 * scale,
            minimum_thickness=1.5 * scale,
            maximum_thickness=3.0 * scale,
            thickness_variation=25.0,
            minimum_draft_angle=0.0,
            draft_angle=0.0,
        )
    )


def _face(shape, test):
    found = [i for i, f in enumerate(shape.Faces) if test(f)]
    return ["Face%d" % (i + 1) for i in found]


def _plane_at(axis, value, wide=0.0):
    def test(f):
        if f.Surface.__class__.__name__ != "Plane":
            return False
        b = f.BoundBox
        lo, hi = {"x": (b.XMin, b.XMax), "y": (b.YMin, b.YMax), "z": (b.ZMin, b.ZMax)}[axis]
        return abs(lo - value) < 1e-6 and abs(hi - value) < 1e-6 and f.Area > wide

    return test


def _readings(result, names):
    lo = [result["faces"][n]["t_min"] for n in names if n in result["faces"]]
    hi = [result["faces"][n]["t_max"] for n in names if n in result["faces"]]
    lo = [v for v in lo if v is not None]
    hi = [v for v in hi if v is not None]
    return (min(lo) if lo else None, max(hi) if hi else None)


def _near(pair, want):
    return pair[0] is not None and abs(pair[0] - want) < TOL and abs(pair[1] - want) < TOL


def check(units):
    import FreeCAD as App

    from fission180 import plastic_advice

    shape = part()
    _print(shape.isValid() and len(shape.Solids) == 1, "%s: the part is one valid solid" % units)
    r = rule(units)
    _print(
        abs(r["thickness"] - 2.0) < 1e-3,
        "%s: the rule's thickness in mm %.4f" % (units, r["thickness"]),
    )
    checks = ("thickness", "variation", "knife", "draft")
    began = time.perf_counter()
    result = plastic_advice.measure_shape(shape, r, App.Vector(0, 0, 1), checks)
    print("advice readings time %s %.2f" % (units, time.perf_counter() - began), flush=True)

    outer = _face(shape, _plane_at("x", 0.0))
    _print(
        _near(_readings(result, outer), 2.0),
        "%s: the wall x 0 reads 2 %s" % (units, _readings(result, outer)),
    )
    back = _face(shape, _plane_at("y", 60.0))
    _print(
        _near(_readings(result, back), 2.0),
        "%s: the wall y 60 reads 2 %s" % (units, _readings(result, back)),
    )
    boss = _face(
        shape,
        lambda f: f.Surface.__class__.__name__ == "Cylinder" and abs(f.Surface.Radius - 3.5) < 1e-6,
    )
    _print(
        _near(_readings(result, boss), 2.0),
        "%s: the boss reads 2 %s" % (units, _readings(result, boss)),
    )
    rib = _face(
        shape,
        lambda f: f.BoundBox.XMin >= 39.99
        and f.BoundBox.XMax <= 70.01
        and f.BoundBox.YMin >= 29.99
        and f.BoundBox.YMax <= 31.21
        and f.BoundBox.ZMax > 2.01,
    )
    rib_t = _readings(result, rib)
    _print(
        len(rib) == 5 and _near(rib_t, 1.2),
        "%s: the rib's 5 faces (sides, ends, top) read 1.2 %s" % (units, rib_t),
    )
    issues = {}
    for n in rib:
        issues.update(result["faces"].get(n, {}).get("issues", {}))
    _print(
        "thin" in issues and abs(issues["thin"] - 1.2) < TOL,
        "%s: the rib is too thin (1.2) %s" % (units, issues),
    )
    pad = _face(shape, lambda f: _plane_at("z", 6.0)(f) and abs(f.Area - 100.0) < 1e-6)
    pad_t = _readings(result, pad)
    _print(_near(pad_t, 6.0), "%s: the floor under the pad reads 6 %s" % (units, pad_t))
    issues = result["faces"].get(pad[0], {}).get("issues", {}) if pad else {}
    _print(
        abs(issues.get("thick", 0) - 6.0) < TOL and abs(issues.get("variation", 0) - 6.0) < TOL,
        "%s: the pad is too thick and varies (6) %s" % (units, issues),
    )
    floor = _face(shape, lambda f: _plane_at("z", 2.0)(f) and f.Area > 1000)
    floor_t = _readings(result, floor)
    _print(
        floor_t[0] is not None and abs(floor_t[0] - 2.0) < TOL,
        "%s: the floor's thinnest reading is 2 %s" % (units, floor_t),
    )
    flagged = [
        n
        for n, data in result["faces"].items()
        if set(data["issues"]) & {"thin", "thick", "variation"} and n not in rib + pad
    ]
    # (the pad's side faces read across it: 10 mm, thick by design)
    pad_sides = _face(
        shape,
        lambda f: f.Surface.__class__.__name__ == "Plane"
        and f.BoundBox.ZMin > 1.99
        and f.BoundBox.ZMax < 6.01
        and f.BoundBox.XMin >= 7.99
        and f.BoundBox.XMax <= 18.01
        and f.BoundBox.YMin >= 39.99,
    )
    wedge_faces = _face(
        shape,
        lambda f: f.BoundBox.XMin >= 9.99 and f.BoundBox.XMax <= 20.01 and f.BoundBox.YMax <= 14.01,
    )
    others = [n for n in flagged if n not in pad_sides + wedge_faces]
    _print(not others, "%s: no other face has a thickness issue %s" % (units, others))
    knives = result["edges"]
    _print(len(knives) == 1, "%s: one knife edge %s" % (units, knives))
    if knives:
        name, angle = list(knives.items())[0]
        edge = shape.getElement(name)
        top = 2.0 + 2.0 / math.tan(math.radians(15.0))
        _print(
            abs(angle - 30.0) < 1e-6 and abs(edge.BoundBox.ZMin - top) < 1e-6,
            "%s: it is the wedge's top edge, 30 degrees (%.6f at z %.4f)"
            % (units, angle, edge.BoundBox.ZMin),
        )


def leaning_and_round_walls():
    """An even 2 mm wall is never thin or uneven, however it leans: beside the edge of a rim
    under a leaning (or curved) wall the ray left through the wall's side after 0.2 mm (too
    thin, said the advice), and from the foot of the wall it ran 2.6 mm into the floor. Of a
    curved lid's two equal halves one was marked for its draft at the parting line."""
    import FreeCAD as App
    import Part

    from fission180 import plastic, plastic_advice
    from fission180 import plastic_advice_core as core

    V = App.Vector
    rule = dict(plastic.rule_for_body(None))
    lean = math.tan(math.radians(12.0))

    def rect(x, y, z):
        corners = [V(-x, -y, z), V(x, -y, z), V(x, y, z), V(-x, y, z)]
        return Part.makePolygon(corners + corners[:1])

    def funnel(x, y, z):
        return Part.makeLoft(
            [rect(x, y, z), rect(x + 20 * lean, y + 20 * lean, z + 20)], True, True
        )

    tray = funnel(30, 20, 0).cut(funnel(28 + 2 * lean, 18 + 2 * lean, 2))
    along = V(1, 0, 0)
    lid = Part.makeCylinder(30, 80, V(-40, 0, 0), along)
    lid = lid.cut(Part.makeCylinder(28, 76, V(-38, 0, 0), along))
    lid = lid.common(Part.makeBox(80, 60, 30, V(-40, -30, 0)))
    for what, shape in (("a tray leaning 12 degrees", tray), ("a curved lid", lid)):
        result = plastic_advice.measure_shape(shape, rule, V(0, 0, 1), core.CHECKS)
        told, upright = [], []
        for name, data in result["faces"].items():
            told += [(name, k, v) for k, v in data["issues"].items() if k != "draft"]
            if "draft" in data["issues"]:
                upright.append(type(shape.getElement(name).Surface).__name__)
        _print(not told, "%s: an even wall, nothing said of its thickness %s" % (what, told))
        want = ["Plane"] * 4 if shape is lid else []  # (its flat ends, inside and out)
        _print(upright == want, "%s: too little draft on %s" % (what, upright or "no face"))
        least = min(d["t_min"] for d in result["faces"].values() if d["t_min"] is not None)
        wall = 2.0 * math.cos(math.radians(12.0)) if shape is tray else 2.0
        _print(
            abs(least - wall) < TOL, "%s: its thinnest reading %.4f (%.4f)" % (what, least, wall)
        )


def main():
    try:
        leaning_and_round_walls()
    except Exception as exc:
        _print(False, "leaning and round walls raised %s: %s" % (type(exc).__name__, exc))
    for units in ("mm", "in"):
        try:
            check(units)
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (units, type(exc).__name__, exc))
    print("advice readings done %d" % len(DONE), flush=True)
