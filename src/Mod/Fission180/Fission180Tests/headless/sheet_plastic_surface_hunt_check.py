# SPDX-License-Identifier: LGPL-2.1-or-later
"""The bug hunt of 2026-12-21 in SHEET METAL, PLASTIC and SURFACE, in real FreeCAD without a
window (Fission180Tests/unit/test_sheet_plastic_surface_hunt_freecad.py runs it). Every case
builds its part with the AI tools (the dialogs' own code) and compares it with sizes worked
out here by hand. docs/fission180/dev/hunt-reports/sheet-plastic-surface.md tells the bugs.

Prints "sps hunt OK|BAD <what>" and "sps hunt done <n>"."""

import json
import math
import os
import tempfile
import traceback

os.environ.setdefault("FISSION180_AI_NAMES", "off")

BOTTOM = {"type": "plane", "normal": [0, 0, -1], "at": {"axis": "z", "value": "min"}, "count": 1}
TOP_EDGES = {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}
_state = {"n": 0, "run": None, "text": ""}


def _print(ok, what):
    _state["n"] += 1
    print("sps hunt %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _near(what, got, want, tol=1e-3):
    ok = got is not None and abs(got - want) <= tol
    _print(ok, "%s: %s (by hand %.5f)" % (what, got if got is None else round(got, 5), want))


def _call(tool, **args):
    """The id the tool made (True without one), None when it refused."""
    from fission180.ai import headless
    from Fission180Tests.headless import runner

    answer = headless.call(tool, args, _state["run"].host)
    _state["text"] = answer["text"]
    return None if answer["is_error"] else (runner._ids_from(answer) or True)


def _data():
    return json.loads(_state["text"][_state["text"].find("{"):])


def _shape(ident):
    from fission180 import bodies

    obj = _state["run"].obj(ident)
    return (obj if bodies.is_body(obj) else bodies.body_of(obj)).Shape


def _sketch(*geometry, **where):
    return _call("create_sketch", plane=where.get("plane", "XY"),
                 offset=where.get("offset", 0), geometry=list(geometry))


def _plate():
    return _call("flange", kind="base", profile=_sketch({"rect": [0, 0, 100, 60]}))


# -- SHEET METAL ---------------------------------------------------------------------------------
def rule_values():
    """A rule's length: an expression in Thickness was refused ("no parameter named
    'Thickness'"), and "1/8 in" in a rule in inches became 3.175 inches."""
    _plate()

    def rule(tool, name, key, value):
        ok = _call(tool, rule=name, set={key: value})
        return _data()["rule"][key] if ok else _state["text"][:120]

    for value, want in (("Thickness*3", "Thickness*3"), ("3 mm", "3.0"), ("1/8 in", "3.175")):
        got = rule("sheet_metal_rule", "Steel (mm)", "bend_radius", value)
        _print(got == want, "a mm rule's bend radius %r is kept as %s" % (value, got))
    for value, want in (("1/8 in", "0.125"), ("3.175 mm", "0.125"), ("1/8", "0.125")):
        got = rule("sheet_metal_rule", "Steel (in)", "bend_radius", value)
        _print(got == want, "an inch rule's bend radius %r is kept as %s" % (value, got))
    for value, want in (("Thickness*3", "Thickness*3"), ("1/8 in", "0.125"), (25.4, "1.0")):
        got = rule("plastic_rule", "Default (in)", "nominal_radius", value)
        _print(got == want, "an inch plastic rule's radius %r is kept as %s" % (value, got))


def library_rule_changed():
    """Changing a library rule the design does not use yet made a rule of that name with the
    default values (Aluminum (mm) became 1 mm thick)."""
    _call("sheet_metal_rule", rule="Aluminum (mm)", set={"k_factor": 0.4})
    rule = _data()["rule"]
    _print((rule["thickness"], rule["k_factor"]) == ("1.5", "0.4"),
           "Aluminum (mm) changed: still 1.5 thick, K 0.4 (%s, %s)"
           % (rule["thickness"], rule["k_factor"]))


def scraps_are_no_bends():
    """A Round corner relief placed Tangent leaves scraps of the bends on the walls: each had
    bend lines of its own (10 degrees) on the flat pattern."""
    _plate()
    _call("flange", kind="edge", edges=TOP_EDGES, height=20, corner_shape="round",
          corner_placement="tangent")
    _call("flat_pattern", face=BOTTOM)
    angles = [round(b["angle_deg"], 3) for b in _data()["bends"]]
    _print(angles == [90.0] * 4, "a tray with Tangent reliefs has its 4 bends: %s" % angles)


def short_bends_stay():
    """...while two real bends of different angles on one line both keep their lines."""
    notched = {"polyline": [[0, 0], [100, 0], [100, 20], [90, 20], [90, 40], [100, 40],
                            [100, 60], [0, 60]]}
    for name, kind in (("rolled hems", "rolled"), ("flanges", None)):
        _call("new_design")
        _call("flange", kind="base", profile=_sketch(notched))
        for y, angle in ((10, 270 if kind else 90), (50, 180 if kind else 45)):
            if kind:
                _call("hem", edges=[[100, y, 1]], type=kind, angle=angle)
            else:
                _call("flange", kind="edge", edges=[[100, y, 1]], height=20, angle=angle)
        _call("flat_pattern", face=BOTTOM)
        angles = sorted(round(b["angle_deg"]) for b in _data()["bends"])
        want = [180, 270] if kind else [45, 90]
        _print(angles == want, "two %s of different angles: bends %s" % (name, angles))


def bend_without_length():
    """Bend radius 0 with K factor 0: the flat said "Standard_ConstructionError"."""
    import FreeCAD as App

    _plate()
    _call("flange", kind="edge", edges=[[100, 30, 1]], height=20)
    flat = App.ActiveDocument.getObject(_call("flat_pattern", face=BOTTOM) or "FlatPattern1")
    _call("sheet_metal_rule", rule="Steel (mm)", set={"bend_radius": 0, "k_factor": 0})
    said = flat.getStatusString()
    _print("K factor" in said and "Standard_" not in said, "the reason names the K factor: " + said)
    _call("sheet_metal_rule", rule="Steel (mm)", set={"k_factor": 0.44})
    _print(flat.isValid(), "with a K factor the flat pattern is back")


def contour_across_itself():
    """A contour flange whose line crosses itself made a broken solid and said Done."""
    for name, points in (
        ("crosses itself", [[0, 0], [50, 0], [50, 30], [25, 30], [25, -10]]),
        ("ends in its own sheet", [[0, 0], [50, 0], [50, 30], [1, 30], [1, 0.5]]),
    ):
        _call("new_design")
        line = _call("create_curve_sketch", plane="XZ", curves=[{"polyline": points}])
        made = _call("flange", kind="contour", profile=line, distance=40)
        _print(made is None and "run into itself" in _state["text"],
               "a contour that %s is refused (%s)" % (name, _state["text"][:90]))


def plate_with_holes():
    """A base flange of a whole sketch filled the holes drawn in it."""
    disc = {"circle": [25, 25, 10]}
    square = {"rect": [0, 0, 50, 50]}
    for name, drawn, want in (
        ("with a hole", [square, disc], 2500 - 100 * math.pi),
        ("with a hole cut in two by a line", [square, disc, {"line": [15, 25, 35, 25]}],
         2500 - 100 * math.pi),
        ("of two squares side by side", [square, {"rect": [50, 0, 90, 50]}], 4500),
    ):
        _call("new_design")
        plate = _call("flange", kind="base", profile=_sketch(*drawn))
        _near("a 1 mm plate " + name, _shape(plate).Volume, want)


def overlapped_corner():
    """Corner Closure, Overlap: the floor of a notched corner ran on under the other flange's
    bend, so the part held too much metal and could not be laid flat."""
    for notch in (2, 5, 20):
        for gap in (0, 0.5):
            _call("new_design")
            side = 60 - notch
            plate = _call("flange", kind="base", profile=_sketch({"polyline": [
                [0, 0], [100, 0], [100, side], [100 - notch, side], [100 - notch, 60], [0, 60]]}))
            _call("flange", kind="edge", edges=[[100, 20, 1]], height=20)
            _call("flange", kind="edge", edges=[[50, 60, 1]], height=20)
            _call("corner_closure", dominant=[100, side, 12], submissive=[100 - notch, 60, 12],
                  alignment="overlap", gap=gap, overlap=1)
            # the floor to where both bends start; each bend (inside radius 1) to where the
            # other starts; the long wall past the short one, which stops the gap short of it
            ring = math.pi / 4 * (2 ** 2 - 1)
            walls = 19 * (60 + 100 - 1 - max(gap, 0.001))  # (0: a hairline, never welded)
            want = 98 * 58 + ring * (58 + 98) + walls
            _near("notch %g, gap %g" % (notch, gap), _shape(plate).Volume, want)
            made = _call("flat_pattern", face=BOTTOM)
            allowance = math.pi / 2 * 1.44
            _near("...laid flat", _data()["volume_mm3"] if made else None,
                  98 * 58 + allowance * (58 + 98) + walls)


def tray_without_a_gap():
    """A rule with a Miter Gap of 0: the tray's walls grew together, its Round corner reliefs
    were refused ("the bend's end at the corner was not found")."""
    _plate()
    _call("sheet_metal_rule", rule="Steel (mm)", set={"miter_gap": 0})
    made = _call("flange", kind="edge", edges=TOP_EDGES, height=20, corner_shape="round")
    _print(made is not None, "a tray with a miter gap of 0 is made: " + _state["text"][:120])
    _call("flat_pattern", face=BOTTOM)
    side = 2 * (math.pi / 2 * 1.44 + 19)  # each way: the bends laid flat and 19 of wall
    size = [96 + side, 56 + side]
    got = _data()["flat_size_mm"]
    _print(all(abs(a - b) < 1e-3 for a, b in zip(got, size)),
           "...and laid flat it is %s (by hand %s)" % (got, [round(x, 4) for x in size]))


# -- PLASTIC -------------------------------------------------------------------------------------
RIM = {"any_of": [{"type": "line", "count": 1, "at": [{"axis": "z", "value": "max"},
                                                      {"axis": axis, "value": end}]}
                  for axis in "xy" for end in ("min", "max")]}


def _box(z, height, open_side):
    """A 60 x 40 box from z up, `height` high, 2 mm walls, open at one end."""
    made = _call("extrude", profile=_sketch({"rect": [0, 0, 60, 40]}, offset=z),
                 distance=height, operation="new_body")
    _call("shell", faces={"type": "plane", "normal": [0, 0, open_side], "count": 1}, thickness=2)
    return made


def _hollow():
    made = _call("extrude", profile=_sketch({"rect": [0, 0, 60, 40]}), distance=20,
                 operation="new_body")
    _call("extrude", profile=_sketch({"rect": [2, 2, 58, 38]}, offset=2), distance=16,
          operation="cut")
    return made


def rest_on_a_closed_box():
    """A Rest over a side wall of a closed hollow box ran its walls up through the whole box;
    a drafted one ran 0.01 mm past the skin, out through the lid."""
    hollow = 60 * 40 * 20 - 56 * 36 * 16
    for name, rect, z, want in (
        # 3 mm out of the floor: a 2 mm plate, 2 mm walls down to the floor's inside, the floor
        # under it opened
        ("under the floor", [20, 10, 40, 30], -3, hollow + 400 * 3 - 256 * (1 + 2)),
        ("as big as the box", [0, 0, 60, 40], -3, hollow + 2400 * 3 - 56 * 36 * (1 + 2)),
        ("on the floor itself", [20, 10, 40, 30], 0, hollow),
    ):
        _call("new_design")
        box = _hollow()
        _call("rest", rect=rect, plane="XY", offset=z, thickness=2, draft=0)
        _near("a rest " + name, _shape(box).Volume, want)
        _print(len(_shape(box).Solids) == 1, "...one solid")
    _call("new_design")
    box = _hollow()
    _call("rest", rect=[0, 0, 60, 40], plane="XY", offset=-3, thickness=2.5, draft=1)
    shape = _shape(box)
    _print(len(shape.Solids) == 1, "a drafted one as big as the box, 2.5 thick: one solid")
    _near("...under the lid", shape.optimalBoundingBox(False, False).ZMax, 20.0, 1e-4)
    for z in (-10, 2, 10):
        _call("new_design")
        box = _hollow()
        _call("rest", rect=[20, 10, 40, 30], plane="XY", offset=z, thickness=2, draft=1)
        _near("a drafted rest at z %d stays under the lid" % z,
              _shape(box).optimalBoundingBox(False, False).ZMax, 20.0, 1e-4)


def groove_takes_the_wall():
    """A Lip And Groove whose groove is as wide as the lid's wall, or deeper than the lid, cut
    the lid's rim off and said Done (also when edited)."""
    from fission180 import timeline_ops
    import FreeCAD as App

    def lip(**more):
        _call("new_design")
        box, lid = _box(0, 20, 1), _box(20, 10, -1)
        options = dict(type="lip_and_groove", lip_width=1, lip_height=1, clearance=0.1,
                       clearance_height=0.1, inner_draft=0, outer_draft=0)
        options.update(more)
        return lid, _call("lip", edges=RIM, of=box, mate=lid, **options)

    whole = 60 * 40 * 10 - 56 * 36 * 8
    for name, more in (("clearance 1", {"clearance": 1}), ("20 mm high", {"lip_height": 20})):
        lid, made = lip(**more)
        _print(made is None, "a lip with %s is refused (%s)" % (name, _state["text"][:110]))
        _near("...and the lid is whole", _shape(lid).Volume, whole)
    lid, made = lip()
    ring = 60 * 40 - (60 - 2.2) * (40 - 2.2)  # the groove: 1 + 0.1 wide from the outside
    _near("the lid with its 1.1 mm deep groove", _shape(lid).Volume, whole - ring * 1.1)
    _print(_call("edit_step", step=made, set={"lip_height": 20}) is None,
           "the same lip edited to 20 mm is refused")
    _near("...and the lid is as it was", _shape(lid).Volume, whole - ring * 1.1)
    # the lid made too low for its groove afterwards: the timeline says so on the Lip
    _call("edit_step", step=made, set={"lip_height": 5})
    _call("edit_step", step=lid, set={"distance": 4})
    failed = [i.name for i in timeline_ops.timeline(App.ActiveDocument).items
              if i.status == "error"]
    _print(failed == [made], "a step that fails in another body shows it: %s" % failed)
    _call("undo")
    failed = [i.name for i in timeline_ops.timeline(App.ActiveDocument).items
              if i.status == "error"]
    _print(not failed, "...and Undo clears it: %s" % failed)


# -- SURFACE -------------------------------------------------------------------------------------
SQUARE = {"polyline": [[0, 0], [30, 0], [30, 20], [0, 20], [0, 0]]}


def _curves(*curves, **where):
    return _call("create_curve_sketch", plane=where.get("plane", "XY"),
                 offset=where.get("offset", 0), curves=list(curves))


def _surface(kind, refs, refs2=None, **options):
    args = {"kind": kind, "refs": refs}
    if refs2:
        args["refs2"] = refs2
    if options:
        args["options"] = options
    return _call("surface", **args)


def faces_at_inside_corners():
    """Extend (Perpendicular) to the inside of an open box: the new faces ran through each
    other at every corner; more than half the box's width went on past the other side."""
    corner = {"polyline": [[0, 0], [30, 0], [30, 20]]}
    for name, line, count, distance, want in (
        ("a box's rim 5 in", SQUARE, 4, 5, 1000 + 2 * (30 + 20) * 5 - 4 * 5 * 5),
        ("a box's rim 9.9 in", SQUARE, 4, 9.9, 1000 + 600 - 10.2 * 0.2),
        ("a box's rim 5 out, rounded", SQUARE, 4, -5, 1000 + 500 + 25 * math.pi),
        ("one corner 5 in", corner, 2, 5, 500 + 250 - 25),
    ):
        _call("new_design")
        walls = _surface("extrude", [{"sketch": _curves(line)}], distance=10)
        rim = {"type": "line", "at": {"axis": "z", "value": "max"}, "count": count}
        made = _surface("extend", [{"step": walls, "edges": rim}], distance=distance,
                        extend_type="perpendicular")
        _near("extend " + name, _shape(made).Area if made else None, want)
    _call("new_design")
    walls = _surface("extrude", [{"sketch": _curves(SQUARE)}], distance=10)
    rim = {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}
    made = _surface("extend", [{"step": walls, "edges": rim}], distance=12,
                    extend_type="perpendicular")
    _print(made is None and "through each other" in _state["text"],
           "12 mm in a box 20 wide is refused: " + _state["text"][:120])


def mitered_ruled_corners():
    """Ruled at an angle with Mitered Corners left every corner open."""
    _call("new_design")
    plate = _surface("patch", [{"sketch": _curves(SQUARE)}])
    band = _surface("ruled", [{"step": plate, "edges": {"type": "line", "count": 4}}],
                    ruled_type="tangent", distance=5, angle=45, mitered=True)
    # each band 5 wide; at a corner both go on to where they meet, 5 cos 45 along the edge
    _near("four bands 5 mm at 45 degrees, mitred", _shape(band).Area,
          100 * 5 + 8 * 0.5 * 5 * 5 * math.cos(math.pi / 4))
    shape = _shape(band)
    owners = type(shape.Faces[0])
    free = sum(e.Length for e in shape.Edges if len(shape.ancestorsOfType(e, owners)) == 1)
    _near("...no side of them is left open: the length of the outside edges", free,
          100 + 100 + 8 * 5 * math.cos(math.pi / 4))


def sweep_round_a_tight_bend():
    """A profile swept round a bend tighter than it is wide came out inside out: the solid had
    -740 mm3 and the step said it was made."""
    for radius in (3, 4.9, 5, 8):
        _call("new_design")
        path = _curves({"arc": [radius, 0, radius, 0, 180]}, plane="XZ")
        disc = _sketch({"circle": [0, 0, 5]})
        ring = _curves({"circle": [0, 0, 5]})
        solid = _call("sweep", profile=disc, path=path, operation="new_body")
        said = _state["text"]
        _call("undo") if solid else None
        pipe = _call("pipe", path={"sketch": path}, section_size=10)
        _print(bool(pipe) == (radius >= 5), "a 10 mm pipe round a %g mm bend: %s"
               % (radius, _state["text"][:70]))
        _call("undo") if pipe else None
        solid = _call("sweep", profile=disc, path=path, operation="new_body")
        skin = _surface("sweep", [{"sketch": ring}], [{"sketch": path}])
        if radius < 5:
            _print(solid is None and skin is None and "bends tighter" in said,
                   "a 5 mm round swept round a %g mm bend is refused" % radius)
            continue
        # Pappus: the section's area (length) times the way of its middle
        way = math.pi * radius
        _near("round a %g mm bend: the solid" % radius, _shape(solid).Volume, 25 * math.pi * way)
        _near("...the surface", _shape(skin).Area, 10 * math.pi * way)


def trim_with_a_sketch_in_the_same_body():
    """A patch, then a circle drawn on it (the sketch goes into the patch's body): Trim with
    the whole sketch said it "does not cut this surface into pieces"."""
    plate = _surface("patch", [{"sketch": _curves(SQUARE)}])
    circle = _curves({"circle": [5, 10, 2]})
    made = _call("surface", kind="trim", refs=[{"sketch": circle}],
                 remove=[{"step": plate, "at": [5, 10, 0]}])
    _print(made is not None, "the circle trims the patch: " + _state["text"][:110])
    _near("...a hole of radius 2 in it", _shape(plate).Area, 600 - 4 * math.pi)


def largest_value_that_fits():
    """An edit a later step cannot follow (a cylinder made lower than the round on its rim):
    the answer named 0.99 mm as the largest height that fits, which does not fit either."""
    circle = _curves({"circle": [0, 0, 10]})
    wall = _surface("extrude", [{"sketch": circle}], distance=30)
    lids = [_surface("patch", [{"step": wall, "edges": {
        "type": "circle", "at": {"axis": "z", "value": end}, "count": 1}}]) for end in ("min", "max")]
    solid = _surface("stitch", [{"step": s} for s in [wall] + lids])
    _call("fillet", edges={"type": "circle", "at": {"axis": "z", "value": "max"}, "count": 1},
          radius=2)
    made = _call("edit_step", step=wall, set={"distance": 1})
    _print(made is None and "fits here" not in _state["text"],
           "a height under the round names no height that fits: " + _state["text"][:200])
    _print(_call("edit_step", step=wall, set={"distance": 2.5}) is not None,
           "...and 2.5 mm, over the round, is built")
    _near("...", _shape(solid).optimalBoundingBox(False, False).ZMax, 2.5)


CASES = [largest_value_that_fits, trim_with_a_sketch_in_the_same_body, tray_without_a_gap, overlapped_corner, faces_at_inside_corners, mitered_ruled_corners, sweep_round_a_tight_bend, rest_on_a_closed_box, groove_takes_the_wall, rule_values, library_rule_changed, scraps_are_no_bends, short_bends_stay,
         bend_without_length, contour_across_itself, plate_with_holes]


def main():
    from Fission180Tests.headless import runner

    _state["run"] = runner.Run(tempfile.mkdtemp(prefix="sps_hunt_"))
    only = [n for n in os.environ.get("SPS_HUNT_CASES", "").split(",") if n]
    for case in CASES:
        if only and case.__name__ not in only:
            continue
        try:
            _call("new_design")
            case()
        except Exception:
            _print(False, "%s raised: %s" % (case.__name__, traceback.format_exc()[-400:]))
    print("sps hunt done %d" % _state["n"], flush=True)
