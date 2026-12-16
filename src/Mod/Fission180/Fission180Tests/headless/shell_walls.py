# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI's Shell with a wall too thick for the part: refused with the largest wall that fits,
and the design left as it was. Run by Fission180Tests/headless/runner.py (its session format),
in real FreeCAD.

Found 2026-12-16: on a block 60 x 40 x 10 open at the top, shell with 30 mm inside answered
"Done" and left an invalid solid 30 mm high in the design (faces of area -400 and 0): the AI's
plain shell step built FreeCAD's Thickness without the checks the Shell dialog makes. And on
round parts those checks passed a wall thicker than the radius: OpenCASCADE offsets the round
face through its axis and out the other side (a 12 mm wall in a cylinder of radius 10 came
back as a hole of radius 2, walls 8 mm thick), so the largest wall "that fits" a 10 mm round
was 19.99 mm (a 0.01 mm side wall), open or closed, and an inside 30 with an outside wall
answered 10.00 mm for the block (the inside wall filled it: no room inside).

* shelling.build itself on parts made with Part (KERNEL_CASES): walls that fit built (with
  their volumes), walls turned inside out refused as too thick (a cylinder's 10.01 and 12 mm,
  open, closed and Both; 6 mm outside a box with a hole of radius 5; a vase's 12 mm; a cone's
  9 mm);
* block 60 x 40 x 10, the top taken away: inside 30 and both 30 refused (largest 9.99 mm,
  the bottom), outside 30 built (an outside wall can be any thickness here) and undone;
* cylinder r 10 x 30: the top taken away with 12 mm inside, and closed (body) with 12 mm,
  refused (largest 9.99 mm, the radius); a 2 mm cup built, then edited to 12 mm: refused
  (largest inside thickness 9.99 mm), the cup as it was.
After every refusal the design is checked: one valid solid, its volume as before, no new
Shell step.
"""

import math

TOP = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
BLOCK = 60.0 * 40.0 * 10.0
CYLINDER = math.pi * 10.0**2 * 30.0
CUP_2 = math.pi * (10.0**2 * 30.0 - 8.0**2 * 28.0)  # the cylinder with a 2 mm wall, top open


def _design(volume, shells):
    """The active design holds one valid solid of `volume` and `shells` Shell steps."""

    def check(answer, run):
        from fission180 import bodies, shelling

        doc = run.doc()
        found = bodies.solid_bodies(doc) if doc is not None else []
        if len(found) != 1:
            return "solid bodies: %s" % [b.Label for b in found]
        shape = found[0].Shape
        if shape.isNull() or not shape.isValid():
            return "the solid is not valid"
        if abs(shape.Volume - volume) > 1e-6 * max(1.0, volume):
            return "volume %.6f, expected %.6f" % (shape.Volume, volume)
        made = [o.Label for o in doc.Objects if shelling.is_shell(o)]
        if len(made) != shells:
            return "Shell steps %s, expected %d" % (made, shells)
        return None

    return check


def _refused(args, largest, words="thickness", tool="shell"):
    return {
        "tool": tool,
        "args": args,
        "expect": "error",
        "contains": ["too thick", "Largest %s that fits here: %s" % (words, largest)],
    }


def _as_before(volume, shells):
    return {"tool": "get_timeline", "args": {}, "check": _design(volume, shells)}


def _kernel_parts():
    """{name: solid} built with Part directly (the shell's own checks, without the AI)."""
    import FreeCAD as App
    import Part

    V = App.Vector
    box = Part.makeBox(60, 40, 10)
    upright = [e for e in box.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > 1]
    ell = Part.makeBox(40, 10, 30).fuse(Part.makeBox(10, 30, 30)).removeSplitter().Solids[0]
    inner = [
        e
        for e in ell.Edges
        if abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > 1
        and abs(e.Vertexes[0].Point.x - 10) < 1e-6
        and abs(e.Vertexes[0].Point.y - 10) < 1e-6
    ]
    points = [V(10, 0, 0), V(14, 0, 10), V(9, 0, 25), V(12, 0, 40)]
    spline = Part.BSplineCurve()
    spline.interpolate(points)
    outline = Part.Wire(
        [
            Part.LineSegment(V(0, 0, 0), points[0]).toShape(),
            spline.toShape(),
            Part.LineSegment(points[-1], V(0, 0, 40)).toShape(),
            Part.LineSegment(V(0, 0, 40), V(0, 0, 0)).toShape(),
        ]
    )
    vase = Part.Face(outline).revolve(V(0, 0, 0), V(0, 0, 1), 360)
    return {
        "cylinder": Part.makeCylinder(10, 30),
        "holed box": box.cut(Part.makeCylinder(5, 10, V(30, 20, 0))).Solids[0],
        "rounded box": box.makeFillet(5, upright),
        "L with an inner round": ell.makeFillet(3, inner),
        "vase": Part.Solid(Part.Shell(vase.Faces)) if vase.ShapeType != "Solid" else vase,
        "cone": Part.makeCone(10, 4, 20),
    }


def _top(shape):
    """The name of the highest face looking up."""
    best = None
    for i, face in enumerate(shape.Faces, start=1):
        if face.Surface.__class__.__name__ != "Plane":
            continue
        u0, u1, v0, v1 = face.ParameterRange
        if face.normalAt((u0 + u1) / 2, (v0 + v1) / 2).z < 0.999:
            continue
        if best is None or face.CenterOfMass.z > best[1]:
            best = ("Face%d" % i, face.CenterOfMass.z)
    return [best[0]]


# the box with its hole (radius 5) and a 4.99 mm wall outside: the hole down to radius 0.01
HOLED_4_99 = 69.98 * 49.98 * 14.99 - (BLOCK - math.pi * 25 * 10) - math.pi * 0.01**2 * 14.99
# (part, top taken away?, direction, shell type, wall, volume: 0 = built but not measured,
# None = refused). Refused: a wall OpenCASCADE builds inside out (a round face offset past its
# centre), so before the fix they came back "valid" with a wrong volume (the cylinder's 12 mm:
# a hole of radius 2; the holed box's 6 mm outside: a phantom hole of radius 1 left where the
# wall fills the hole).
KERNEL_CASES = [
    ("cylinder", True, "inside", "sharp", 9.99, math.pi * (100 * 30 - 0.01**2 * 20.01)),
    ("cylinder", True, "inside", "sharp", 10.01, None),
    ("cylinder", True, "inside", "rounded", 12, None),
    ("cylinder", True, "both", "sharp", 12, None),
    ("cylinder", False, "inside", "sharp", 9.99, math.pi * (100 * 30 - 0.01**2 * 10.02)),
    ("cylinder", False, "inside", "sharp", 12, None),
    ("holed box", True, "outside", "sharp", 4.99, HOLED_4_99),
    ("holed box", True, "outside", "sharp", 6, None),
    ("rounded box", True, "inside", "sharp", 4, 0),
    ("rounded box", True, "outside", "rounded", 10, 0),
    ("L with an inner round", True, "outside", "rounded", 2.9, 0),
    ("vase", True, "inside", "sharp", 2, 0),
    ("vase", True, "both", "rounded", 1, 0),
    ("vase", True, "inside", "sharp", 12, None),
    ("cone", False, "inside", "sharp", 2, 0),
    ("cone", False, "inside", "sharp", 9, None),
]


def _kernel_walls(answer, run):
    """KERNEL_CASES with shelling.build itself: a wall that fits is built (with its volume
    where one is given), one too thick is refused as too thick."""
    from fission180 import shelling

    parts = _kernel_parts()
    problems = []
    for name, opened, direction, kind, wall, volume in KERNEL_CASES:
        shape = parts[name]
        options = {"direction": direction, "inside": wall, "outside": wall, "shell_type": kind}
        what = "%s%s %s %s %g mm" % (name, " open" if opened else " closed", direction, kind, wall)
        try:
            made = shelling.build(shape, _top(shape) if opened else [], options)
        except shelling.ShellError as exc:
            if volume is not None:
                problems.append("%s refused: %s" % (what, exc))
            elif "too thick" not in str(exc):
                problems.append("%s refused without 'too thick': %s" % (what, exc))
            continue
        if volume is None:
            problems.append("%s built (%.3f mm3): a wall turned inside out" % (what, made.Volume))
        elif not made.isValid():
            problems.append("%s built a broken solid" % what)
        elif volume and abs(made.Volume - volume) > 1e-6 * volume:
            problems.append("%s volume %.6f, expected %.6f" % (what, made.Volume, volume))
    return "; ".join(problems) or None


def _fresh(name, geometry, distance, volume):
    """A new design with one solid: the sketch's geometry extruded `distance` (each case starts
    from its own, so one that fails does not fail the next ones)."""
    return [
        {"tool": "new_design", "args": {"name": name}},
        {
            "tool": "create_sketch",
            "args": {"plane": "XY", "geometry": geometry},
            "save": "sw_sketch",
        },
        {"tool": "extrude", "args": {"profile": "$sw_sketch", "distance": distance}},
        _as_before(volume, 0),
    ]


RECT = [{"rect": [0, 0, 60, 40]}]
ROUND = [{"circle": [0, 0, 10]}]

SESSION = (
    # the shell's own checks on parts built with Part (round, holed, free-form, coned)
    [{"tool": "get_help", "args": {"topic": "checking"}, "check": _kernel_walls}]
    # the reported case: "Done" with an invalid solid 30 mm high
    + _fresh("ShellWallsInside", RECT, 10, BLOCK)
    + [
        _refused({"faces": TOP, "direction": "inside", "thickness": 30}, "9.99 mm"),
        _as_before(BLOCK, 0),
    ]
    # both: the inside wall filled the block (10.00 mm "fitted")
    + _fresh("ShellWallsBoth", RECT, 10, BLOCK)
    + [
        _refused({"faces": TOP, "direction": "both", "thickness": 30}, "9.99 mm"),
        _as_before(BLOCK, 0),
    ]
    # an outside wall can be any thickness here
    + _fresh("ShellWallsOutside", RECT, 10, BLOCK)
    + [
        {"tool": "shell", "args": {"faces": TOP, "direction": "outside", "thickness": 30}},
        _as_before(120.0 * 100.0 * 40.0 - BLOCK, 1),
        {"tool": "undo", "args": {}},
        _as_before(BLOCK, 0),
    ]
    # a wall thicker than the radius: turned inside out ("Done", a hole of radius 2)
    + _fresh("ShellWallsRound", ROUND, 30, CYLINDER)
    + [
        _refused({"faces": TOP, "direction": "inside", "thickness": 12}, "9.99 mm"),
        _as_before(CYLINDER, 0),
    ]
    + _fresh("ShellWallsRoundClosed", ROUND, 30, CYLINDER)
    + [
        _refused({"body": True, "direction": "inside", "thickness": 12}, "9.99 mm"),
        _as_before(CYLINDER, 0),
    ]
    + _fresh("ShellWallsCup", ROUND, 30, CYLINDER)
    + [
        {"tool": "shell", "args": {"faces": TOP, "thickness": 2}, "save": "sw_cup"},
        _as_before(CUP_2, 1),
        _refused(
            {"step": "$sw_cup", "set": {"thickness": 12}},
            "9.99 mm",
            words="inside thickness",
            tool="edit_step",
        ),
        _as_before(CUP_2, 1),
    ]
)
