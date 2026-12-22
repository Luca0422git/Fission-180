# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI app building sheet metal and plastic parts (the parity round, 2026-12-22): what the six parts
it was given showed (a bracket with hems and countersunk holes, a U-channel cut across its
bends, a chassis with its lid, a snap-fit battery box, a two-part case, a knob), each case the
call that went wrong, through the tool layer (fission180/ai/headless.py). In real FreeCAD without a
window; run by Fission180Tests/unit/test_ai_sheet_plastic_freecad.py. Prints "ai sheet plastic check
BAD <what>" for every failed check and "ai sheet plastic check done <n>" at the end. Every
expected number is worked out by hand (the formula is in the case).

1. A Web, or a Rib, between a hub and a drafted wall stopped where the wall is nearest: a gap
   of up to 0.13 mm under it. In a lid 2 mm deep, Extend did not reach the walls at all.
2. A countersunk hole was laid flat, and written to the DXF, as wide as its mouth.
3. edit_step on a flange's or a hem's bend radius said Done and changed nothing; get_step
   showed a bend radius of 1 mm for a 1.5 mm bend.
4. An M4 hole asked for a countersunk screw's head came out plain.
5. Lip on the other body left that body the active one: the next sketch went into it.
6. A snap fit's base fillet ran into the wall beside the hook.
7. plastic_rule never reached the lid's component; design_advice left the lid out without a word.
8. What the answers left open: where the bends lie after an Unfold, how many bends a cut-up
   bend is, which body got which side of a boss.
9. The second list: where two bodies overlap, several dimensions in one call, holes countersunk
   from both sides or over the sheet's edge, a tray's corner reliefs made once.
"""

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
    print("ai sheet plastic check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _near(got, want, tol, what):
    ok = got is not None and abs(got - want) <= tol
    _print(ok, "%s: %s, by hand %.4f" % (what, got, want))


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for case in (
        case_web_to_drafted_wall,
        case_web_in_a_shallow_lid,
        case_countersink_flat,
        case_pocket_flat,
        case_bend_radius_edits,
        case_hem_values,
        case_countersunk_screw,
        case_unfold_says_where,
        case_flat_pattern_once,
        case_lip,
        case_snap_fit,
        case_boss_and_rules,
        case_overlap_says_where,
        case_several_dimensions,
        case_both_sides_and_edges,
        case_corner_reliefs_once,
    ):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("ai sheet plastic check done %d" % _count[0], flush=True)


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
    return json.loads(text[text.index("{") :])


def body(label):
    found = [
        o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body" and o.Label == label
    ]
    return found[0]


def volume(label):
    return body(label).Shape.Volume


def rect(x0, y0, x1, y1):
    return {"rect": [x0, y0, x1, y1]}


# -- ribs and webs --------------------------------------------------------------------------------
def _knob():
    """A knob: 40 across, 18 high, 2 degrees of draft, 2 mm walls open below, a 12 mm hub."""
    call("new_design", {"name": "Knob"})
    call("create_sketch", {"plane": "XY", "geometry": [{"circle": [0, 0, 20]}], "name": "Outline"})
    call("extrude", {"profile": "Outline", "distance": 18, "taper": -2, "name": "Knob"})
    call("shell", {"faces": {"normal": [0, 0, -1], "count": 1}, "thickness": 2})
    call("create_sketch", {"plane": "XY", "geometry": [{"circle": [0, 0, 6]}], "name": "Hub"})
    under = {"normal": [0, 0, -1], "at": {"axis": "z", "value": 16}, "count": 1}
    call("extrude", {"profile": "Hub", "operation": "join", "to": {"face": under}})


def _spoke(thick, z0, z1):
    """The volume between the hub (radius 6) and the inside of the drafted skirt, `thick` wide
    and centred on the x axis, from z0 to z1: Simpson over the height and the width."""
    lean = math.tan(math.radians(2))

    def length(z, y):
        inside = 20 - z * lean - 2 / math.cos(math.radians(2))
        return math.sqrt(inside**2 - y * y) - math.sqrt(36 - y * y)

    def simpson(fn, a, b, n=20):
        h = (b - a) / n
        return (
            h
            / 3
            * sum((1 if i in (0, n) else 4 if i % 2 else 2) * fn(a + i * h) for i in range(n + 1))
        )

    return simpson(lambda z: simpson(lambda y: length(z, y), -thick / 2, thick / 2), z0, z1)


def case_web_to_drafted_wall():
    _knob()
    before = volume("Knob")
    call(
        "create_curve_sketch",
        {"plane": "XY", "offset": 6, "curves": [{"line": [7, 0, 15, 0]}], "name": "Spoke"},
    )
    call("web", {"curves": "Spoke", "thickness": 1.2, "extend": True})
    want = _spoke(1.2, 6, 16)
    _near(volume("Knob") - before, want, 0.01, "a web fills up to the drafted skirt")
    advice = data(call("design_advice", {"checks": ["knife", "undercut"], "bodies": ["Extrude1"]}))
    _print(not advice["issues"], "no sliver is left beside the web: %s" % advice["summary"])
    call("undo")
    _near(volume("Knob"), before, 1e-6, "undo takes the web away")
    call(
        "create_curve_sketch",
        {"plane": "XZ", "curves": [{"line": [7, 6, 15, 6]}], "name": "Rib line"},
    )
    call("rib", {"curves": "Rib line", "thickness": 1.2})
    _near(volume("Knob") - before, want, 0.01, "a rib fills up to the hub and the skirt")
    advice = data(call("design_advice", {"checks": ["knife", "undercut"], "bodies": ["Extrude1"]}))
    _print(not advice["issues"], "no sliver is left beside the rib: %s" % advice["summary"])


def case_web_in_a_shallow_lid():
    call("new_design", {"name": "Lid"})
    call("create_sketch", {"plane": "XY", "geometry": [rect(0, 0, 110, 72)], "name": "Outline"})
    call("extrude", {"profile": "Outline", "distance": 10, "name": "Lid"})
    call("shell", {"faces": {"normal": [0, 0, -1], "count": 1}, "thickness": 2})
    before = volume("Lid")
    lines = [{"line": [30, 8, 30, 64]}, {"line": [85, 8, 85, 64]}]
    call("create_curve_sketch", {"plane": "XY", "offset": 6, "curves": lines, "name": "Ribs"})
    call("web", {"curves": "Ribs", "thickness": 1.2, "extend": True})
    # two webs, 1.2 thick, 2 deep (z 6 to 8), from wall to wall: 72 - 2 x 2 = 68 long
    _near(volume("Lid") - before, 2 * 1.2 * 2 * 68, 1e-3, "webs 2 mm deep reach both walls")


# -- sheet metal ----------------------------------------------------------------------------------
def _bracket(thickness=1.0):
    """An 80 x 50 shelf with an 80 wide wall, 60 high inside, bent up at y = 50."""
    call("new_design", {"name": "Bracket"})
    rule = {"rule": "Sheet", "from": "Steel (mm)", "set": {"thickness": thickness}, "active": True}
    call("sheet_metal_rule", rule)
    call("create_sketch", {"plane": "XY", "geometry": [rect(0, 0, 80, 50)], "name": "Shelf"})
    call("flange", {"kind": "base", "profile": "Shelf", "name": "Bracket"})
    return call("flange", {"kind": "edge", "edges": [[40, 50, thickness]], "height": 60})


def _flat(thickness):
    face = {"normal": [0, 0, 1], "at": {"axis": "z", "value": thickness}, "count": 1}
    return call("flat_pattern", {"face": face})


def _dxf(options=None):
    path = os.path.join(tempfile.mkdtemp(), "flat.dxf")
    said = call("export_flat_pattern", dict(options or {}, path=path))
    from fission180 import drawing_core

    with open(path) as handle:
        entities = drawing_core.read_dxf_entities(handle.read())
    circles = {}
    for kind, codes in entities:
        if kind == "CIRCLE":
            circles.setdefault(codes[8][0], []).append(round(float(codes[40][0]), 4))
    return said, circles


def _wall_hole(thickness, extra):
    face = {"normal": [0, -1, 0], "at": {"axis": "y", "value": 50 - thickness}, "count": 1}
    args = {"face": face, "at": [40, 50 - thickness, 30], "diameter": 4, "through_all": True}
    return call("hole", dict(args, **extra))


def _flat_area(thickness):
    """Of the bracket laid flat: 80 wide; the shelf 50 - R - T, the bend pi/2 (R + 0.44 T), the
    wall 60 + T - R - T (R = T)."""
    t = thickness
    return 80 * ((50 - 2 * t) + math.pi / 2 * 1.44 * t + (60 + t - 2 * t))


def case_countersink_flat():
    t = 2.0
    _bracket(t)
    _wall_hole(t, {"countersink": {"diameter": 7, "angle": 90}})
    facts = data(_flat(t))
    # the hole: a cone from 3.5 to 2 radius, 1.5 deep, then a cylinder of radius 2, 0.5 deep
    cone = math.pi * 1.5 / 3 * (3.5**2 + 3.5 * 2 + 2**2)
    want = _flat_area(t) * t - cone - math.pi * 4 * 0.5
    _near(facts["volume_mm3"], want, 0.01, "the flat keeps the countersink")
    _print(
        facts["openings"]["cut_through"] == 1, "one opening goes through: %s" % facts["openings"]
    )
    said, circles = _dxf()
    _print(circles.get("INTERIOR_PROFILES") == [2.0], "the laser cuts 4 mm, not 7: %s" % circles)
    _print(circles.get("FEATURE_PROFILES_UP") == [3.5], "the mouth has its own layer: %s" % circles)
    _print("FEATURE_PROFILES_UP" in said, "the answer says so: %s" % said[-200:])


def case_pocket_flat():
    t = 2.0
    _bracket(t)
    args = {"plane": "XY", "geometry": [{"circle": [20, 20, 5]}], "name": "Recess"}
    call("create_sketch", args)
    call("extrude", {"profile": "Recess", "operation": "cut", "distance": 1})
    facts = data(_flat(t))  # (from the top; the recess is in the underside)
    _near(facts["volume_mm3"], _flat_area(t) * t - math.pi * 25, 0.01, "a recess below stays one")
    _said, circles = _dxf()
    _print(
        circles == {"FEATURE_PROFILES_DOWN": [5.0]},
        "a recess is not on a cutting layer: %s" % circles,
    )


def case_bend_radius_edits():
    said = _bracket(1.5)
    _print("61.5 mm high over the outside" in said, "the wall's height is said: %s" % said[-170:])
    shown = data(call("get_step", {"step": "Flange2"}))
    _near(shown["definition"]["bend_radius"], 1.5, 1e-9, "get_step shows the rule's bend radius")
    _near(shown["values"]["Bend Radius"], 1.5, 1e-9, "and so do its values")
    _print("width" not in shown["definition"], "a full wide wall shows no width")

    def section(r, t=1.5, high=61.5):
        return (50 - r - t) * t + (high - r - t) * t + math.pi / 4 * ((r + t) ** 2 - r * r)

    _near(volume("Bracket"), 80 * section(1.5), 1e-3, "the bracket bent with the rule's radius")
    call("edit_step", {"step": "Flange2", "set": {"bend_radius": 3}})
    _near(volume("Bracket"), 80 * section(3), 1e-3, "bend_radius 3 is bent with 3")
    call("edit_step", {"step": "Flange2", "set": {"override_bend_radius": False}})
    shown = data(call("get_step", {"step": "Flange2"}))
    _near(shown["definition"]["bend_radius"], 1.5, 1e-9, "back to the rule's, and shown so")
    call("sheet_metal_rule", {"rule": "Sheet", "set": {"bend_radius": 2}})
    shown = data(call("get_step", {"step": "Flange2"}))
    _near(shown["definition"]["bend_radius"], 2, 1e-9, "an edited rule shows in the step")
    _near(volume("Bracket"), 80 * section(2), 1e-3, "and is what it is bent with")
    call("undo")
    shown = data(call("get_step", {"step": "Flange2"}))
    _near(shown["definition"]["bend_radius"], 1.5, 1e-9, "undo of the rule's edit: 1.5 again")
    _near(volume("Bracket"), 80 * section(1.5), 1e-3, "and bent so")


def case_hem_values():
    _bracket(1.0)
    said = call("hem", {"edges": [[40, 0, 1]], "type": "flat", "bend_radius": 3}, fails=True)
    _print("it takes length" in said, "a flat hem has no bend radius: %s" % said[:160])
    said = call("hem", {"edges": [[40, 0, 0]], "type": "open", "length": 6, "gap": 1})
    low = body("Bracket").Shape.BoundBox.ZMin  # the bottom edge: 1 gap + 1 sheet below z = 0
    _near(low, -2, 1e-6, "a bottom edge's hem curls under")
    _print("with the picked edges" in said, "and the answer says it: %s" % said[-120:])
    said = call("edit_step", {"step": "Hem1", "set": {"radius": 3}}, fails=True)
    _print("radius means nothing for a hem of type open" in said, "an edit too: %s" % said[:160])
    options = data(call("get_step", {"step": "Hem1"}))["definition"]["options"]
    _print("radius" not in options and options["gap"] == 1, "get_step: only what it uses")
    before = volume("Bracket")
    call("undo")
    call("hem", {"edges": [[40, 0, 1]], "type": "rope"})
    before = volume("Bracket")
    call("edit_step", {"step": "Hem1", "set": {"bend_radius": 2}})
    _print(abs(volume("Bracket") - before) > 0.1, "a rope hem's bend radius is taken")


def case_countersunk_screw():
    _bracket(1.5)
    args = {"tap_type": "clearance", "size": "4", "fastener": "countersunk", "fastener_head": True}
    face = {"normal": [0, -1, 0], "at": {"axis": "y", "value": 48.5}, "count": 1}
    before = volume("Bracket")
    said = call("hole", dict(args, face=face, at=[40, 48.5, 30], through_all=True))
    # M4 (ISO 10642): an 8.96 mm, 90 degree head in a 4.5 mm hole; the sheet is thinner than
    # the cone is deep (2.23): radius 4.48 at the front, 2.98 at the back
    want = math.pi * 1.5 / 3 * (4.48**2 + 4.48 * 2.98 + 2.98**2)
    _near(before - volume("Bracket"), want, 1e-3, "a countersunk screw's hole is countersunk")
    _print(
        "to 5.96 mm on the far side" in said,
        "a cone deeper than the sheet is said: %s" % said[-230:],
    )


def case_unfold_says_where():
    call("new_design", {"name": "Channel"})
    rule = {"rule": "Alu 2", "from": "Aluminum (mm)", "set": {"thickness": 2}, "active": True}
    call("sheet_metal_rule", rule)
    line = [{"polyline": [[0, 30], [0, 0], [60, 0], [60, 30]]}]
    call("create_curve_sketch", {"plane": "YZ", "curves": line, "name": "Profile"})
    call("flange", {"kind": "contour", "profile": "Profile", "distance": 200, "name": "Channel"})
    face = {"normal": [0, 0, 1], "at": {"axis": "z", "value": 2}, "count": 1}
    said = call("unfold", {"face": face, "all": True})
    # each bend's strip: pi/2 (2 + 0.44 x 2) = 4.5239 wide, from y = 4 to -0.5239 and from 56 up
    ends = sorted({round(float(y), 3) for y in re.findall(r"\[[-\d.]+, ([-\d.]+), 2\]", said)})
    _print(ends == [-0.524, 4.0, 56.0, 60.524], "the bends' places are said: %s" % ends)
    cuts = [rect(40, -10, 60, 12), rect(80, 48, 110, 68), rect(120, -10, 130, 12)]
    call("create_sketch", {"plane": "XY", "offset": 2, "geometry": cuts, "name": "Cuts"})
    cut = {"profile": "Cuts", "operation": "cut", "through_all": True, "flip": True}
    call("extrude", cut)
    call("refold")
    said = _flat(2)
    _print("5 bends on 2 fold lines" in said, "a cut-up bend is one fold line: %s" % said[:150])
    lines = [b["fold_line"] for b in data(said)["bends"]]
    _print(sorted(lines) == [1, 1, 1, 2, 2], "each piece says which: %s" % lines)
    # flat: 200 x (60 - 8 + 2 (30 - 4) + 2 x 4.5239), less the three cuts
    area = 200 * (52 + 52 + 2 * math.pi / 2 * 2.88) - 20 * 22 - 30 * 20 - 10 * 22
    _near(data(said)["volume_mm3"], 2 * area, 0.01, "and the flat has the cuts")


def case_flat_pattern_once():
    from fission180 import flatpattern

    _bracket(1.0)
    count = [0]
    unfold = flatpattern.unfolder.unfold

    def counted(*args, **kwargs):
        count[0] += 1
        return unfold(*args, **kwargs)

    flatpattern.unfolder.unfold = counted
    try:
        first = data(_flat(1))
        _print(count[0] == 1, "a flat pattern unfolds the part once: %d" % count[0])
        call("edit_step", {"step": "Flange2", "set": {"height": 40}})
        _print(count[0] == 2, "and once more when the part changes: %d" % count[0])
    finally:
        flatpattern.unfolder.unfold = unfold
    fp = flatpattern.all_of(App.ActiveDocument)[0]
    now = flatpattern.flat_solid(fp).BoundBox.YLength
    _near(now, first["flat_size_mm"][1] - 20, 1e-3, "the flat follows the shorter wall")


# -- plastic ----------------------------------------------------------------------------------------
def _halves(lid_high, name="Case"):
    """A 60 x 36 box, 19 high, and its lid on top in a component of its own, 2 mm walls."""
    call("new_design", {"name": name})
    call("plastic_rule", {"rule": "ABS 2 mm"})
    call("create_sketch", {"plane": "XY", "geometry": [rect(0, 0, 60, 36)], "name": "Box outline"})
    call("extrude", {"profile": "Box outline", "distance": 19, "name": "Box"})
    corners = {"type": "line", "parallel": [0, 0, 1], "count": 4}
    call("fillet", {"edges": corners, "radius": 4})
    call("shell", {"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": 2})
    call("new_component", {"label": "Lid"})
    outline = {"plane": "XY", "offset": 19, "geometry": [rect(0, 0, 60, 36)], "name": "Lid outline"}
    call("create_sketch", outline)
    call("extrude", {"profile": "Lid outline", "distance": lid_high, "name": "Lid"})
    if lid_high > 2:
        call("shell", {"faces": {"normal": [0, 0, -1], "count": 1}, "thickness": 2})


def case_lip():
    from fission180 import bodies

    _halves(8)
    square = {"inner_draft": 0, "outer_draft": 0, "lip_width": 1, "lip_height": 1}
    box = volume("Box")
    said = call("lip", dict(square, rim="inner", of="Shell1"))
    # the band 1 wide along the inside outline (56 x 32, its corners rounded 2)
    around = 2 * (52 + 28) + 2 * math.pi * 2
    _near(volume("Box") - box, around + math.pi, 1e-3, "rim inner: a lip all round the inside")
    _print("On Box: lip 1 wide x 1 high; on Lid: groove" in said, "who got what: %s" % said[-160:])
    # (the groove follows from the lip and its room: 0.1 on each side, 0.2 below by default)
    _print("groove 1.2 wide x 1.1 deep" in said, "the groove as it was cut: %s" % said[-260:])
    call(
        "create_sketch",
        {"plane": "XY", "offset": 27, "geometry": [{"circle": [30, 18, 2]}], "name": "LED"},
    )
    sketch = [o for o in App.ActiveDocument.Objects if o.Label == "LED"][0]
    owner = bodies.body_of(sketch)
    _print(
        owner is body("Lid"), "the next sketch goes into the lid, still active: %s" % owner.Label
    )
    call("undo")
    call("undo")
    _near(volume("Box"), box, 1e-6, "undo takes the lip away")
    call("lip", dict(square, rim="outer", of="Shell1", type="lip"))
    around = 2 * (52 + 28) + 2 * math.pi * 4  # the outside outline (60 x 36, rounded 4), inwards
    _near(volume("Box") - box, around - math.pi, 1e-3, "rim outer: along the outside")
    said = call("lip", {"rim": "inner", "edges": {"type": "line", "count": 4}}, fails=True)
    _print("one of them" in said, "edges and rim together are refused: %s" % said[:140])


def case_snap_fit():
    _halves(2)
    args = {"plane": "XY", "offset": 19, "points": [[2.1, 18], [57.9, 18]], "name": "Hooks"}
    args.update(rotation="independent", angles=[180, 0], length=10, width=8)
    said = call("snap_fit", args)
    found = data(call("interference"))
    _print(not found["pairs"], "the hooks stand clear of the box: %s" % found["pairs"])
    _print(
        "2 hooks on Lid" in said and "2 grooves in Box" in said, "who got what: %s" % said[-330:]
    )
    low = body("Lid").Shape.BoundBox.ZMin  # the beam: 10 long under z = 19
    _near(low, 9, 1e-6, "the hooks end where the beam does, and so does the lid's box")
    # and the lid is all there: the fillet is still on the hooks' other sides
    call("edit_step", {"step": "SnapFit1", "set": {"fillet": 0}})
    plain = volume("Lid")
    call("undo")
    _print(volume("Lid") > plain + 1, "the root is still rounded away from the wall")


def case_boss_and_rules():
    _halves(8)
    said = call("boss", {"points": [[10, 18]], "plane": "XY", "offset": 19, "name": "Screw"})
    _print(
        "Head side in Lid" in said and "Thread side in Box" in said,
        "the boss's sides: %s" % said[-420:-200],
    )
    _print("Lid is in a component without a plastic rule" in said, "and that the lid has no rule")
    said = call("design_advice", {"limit": 1})
    _print(said.startswith("NOT checked: Lid"), "advice names the body it left out: %s" % said[:90])
    said = call("plastic_rule", {"rule": "ABS 2 mm"})  # (the lid's component is the active one)
    _print(data(said)["assigned_to"] == ["Lid"], "the rule goes to the active component")
    names = [b["material"] for b in data(call("physical_properties"))["bodies"]]
    _print(names == ["ABS Plastic"] * 2, "both halves are ABS: %s" % names)
    facts = data(call("design_advice", {"limit": 1}))
    _print(len(facts["bodies"]) == 2 and "not_checked" not in facts, "both halves are checked")
    said = call("plastic_rule", {"rule": "PC 2 mm", "component": "all"})
    _print(
        data(said)["components"] == {"the design": "PC 2 mm", "Lid": "PC 2 mm"},
        "all: the design and every component",
    )


# -- the second list ------------------------------------------------------------------------------
def case_overlap_says_where():
    call("new_design", {"name": "Overlap"})
    call("create_sketch", {"plane": "XY", "geometry": [rect(0, 0, 40, 30)], "name": "A"})
    call("extrude", {"profile": "A", "distance": 10, "name": "Low"})
    call("new_component", {"label": "Top"})
    three = [rect(30, 0, 60, 30), rect(-5, 0, 5, 30), rect(-5, 40, 60, 50)]
    call("create_sketch", {"plane": "XY", "offset": 9, "geometry": three, "name": "B"})
    call("extrude", {"profile": "B", "distance": 10, "name": "Top"})
    said = call("interference")
    pair = data(said)["pairs"][0]
    # 10 x 30 x 1 at x 30 to 40, and 5 x 30 x 1 at x 0 to 5
    _near(pair["volume_mm3"], 450, 1e-6, "two places overlap")
    boxes = [(p["box_mm"]["min"], p["box_mm"]["max"]) for p in pair["places"]]
    want = [([30, 0, 9], [40, 30, 10]), ([0, 0, 9], [5, 30, 10])]
    _print(boxes == want, "each with its box, the biggest first: %s" % boxes)
    first = pair["places"][0]
    _print(
        (first["thinnest_mm"], first["thinnest_along"]) == (1, "z"), "how far to move: 1 along z"
    )
    lower = first["faces"][pair["ids"][0]][0]
    _print(lower["normal"] == [0, 0, 1], "the top of the lower body bounds it: %s" % lower)
    picked = data(call("query_geometry", {"of": pair["ids"][0], "select": lower["ref"]}))
    _print(picked["count"] == 1, "and its ref picks it")
    said = call("check_design")
    _print("x 30 to 40, y 0 to 30, z 9 to 10" in said, "check_design says it too: %s" % said[:200])


def case_several_dimensions():
    call("new_design", {"name": "Dimensions"})
    shapes = [dict(rect(0, 0, 40, 30), name="a"), {"circle": [30, 15, 4], "name": "h"}]
    call("create_sketch", {"plane": "XY", "geometry": shapes, "name": "Outline"})
    call("extrude", {"profile": "Outline", "distance": 10, "name": "Plate"})
    doc = App.ActiveDocument
    steps = doc.UndoCount
    several = [
        {"constraint": "a.width", "value": 60},
        {"constraint": "h.x", "value": 50},
        {"constraint": "a.height", "expression": "10 mm * 2"},
        {"constraint": "h.y", "value": 10},
    ]
    said = call("set_sketch_dimension", {"sketch": "Outline", "set": several})
    _near(volume("Plate"), (60 * 20 - math.pi * 16) * 10, 1e-6, "four dimensions in one call")
    _print(doc.UndoCount == steps + 1, "one undo step: %d" % (doc.UndoCount - steps))
    _print("a.width = 60" in said and "h.y = 10" in said, "each is said: %s" % said[:120])
    twice = [{"constraint": "a.width", "value": 5}, {"constraint": "a.width", "value": 6}]
    call("set_sketch_dimension", {"sketch": "Outline", "set": twice}, fails=True)
    bad = [{"constraint": "a.width", "value": 70}, {"constraint": "h.diameter", "value": -3}]
    call("set_sketch_dimension", {"sketch": "Outline", "set": bad}, fails=True)
    _near(volume("Plate"), (60 * 20 - math.pi * 16) * 10, 1e-6, "a refused one changes none")
    call("undo")
    _near(volume("Plate"), (40 * 30 - math.pi * 16) * 10, 1e-6, "undo takes all four back")


def _cone(a, b, high):
    return math.pi * high / 3 * (a * a + a * b + b * b)


def case_both_sides_and_edges():
    t = 3.0
    _bracket(t)
    _wall_hole(t, {"countersink": {"diameter": 6, "angle": 90}})
    back = {"normal": [0, 1, 0], "at": {"axis": "y", "value": 50}, "count": 1}
    args = {"face": back, "at": [40, 50, 30], "diameter": 5, "through_all": True}
    said = call("hole", args)  # (the point lies in the first hole: drilled there all the same)
    _print("x 37.5 to 42.5" in said, "on the first hole's centre, not its rim: %s" % said[-130:])
    call("undo")
    args = {"plane": "XZ", "offset": 50, "geometry": [{"circle": [40, 30, 1]}], "name": "Back"}
    call("create_sketch", args)
    args = {"sketch": "Back", "diameter": 4, "through_all": True}
    call("hole", dict(args, countersink={"diameter": 7, "angle": 90}))
    # both mouths: 3 to 2 over 1 mm, 3.5 to 2 over 1.5 mm, and 0.5 mm of bore between them
    cut = _cone(3, 2, 1) + _cone(3.5, 2, 1.5) + math.pi * 4 * 0.5
    facts = data(_flat(t))
    _near(facts["volume_mm3"], _flat_area(t) * t - cut, 0.01, "countersunk from both sides")
    said, circles = _dxf()
    want = {
        "INTERIOR_PROFILES": [2.0],
        "FEATURE_PROFILES_UP": [3.0],
        "FEATURE_PROFILES_DOWN": [3.5],
    }
    _print(circles == want, "cut at the waist, a mouth on each side: %s" % circles)

    from fission180 import flatpattern

    _bracket(t)
    face = {"normal": [0, 0, 1], "at": {"axis": "z", "value": t}, "count": 1}
    args = {"face": face, "at": [0, 20, t], "diameter": 4, "through_all": True}
    call("hole", dict(args, countersink={"diameter": 8, "angle": 90}))
    # half of it, the centre on the shelf's edge: 4 to 2 over 2 mm, then 1 mm of bore
    cut = (_cone(4, 2, 2) + math.pi * 4) / 2
    facts = data(_flat(t))
    _near(facts["volume_mm3"], _flat_area(t) * t - cut, 0.01, "a countersink over the edge")
    fp = flatpattern.all_of(App.ActiveDocument)[0]
    found = flatpattern.dxf_profiles(fp)
    arcs = sorted({round(e[3], 4) for e in found["outer"] if e[0] == "arc"})
    _print(arcs == [2.0], "the outline is cut at the bore, not at the mouth: %s" % arcs)
    arcs = sorted({round(e[3], 4) for e in found["up"] if e[0] == "arc"})
    _print(arcs == [4.0], "the mouth is on its own layer: %s" % arcs)


def case_corner_reliefs_once():
    from fission180 import sheetmetal_relief

    call("new_design", {"name": "Tray"})
    call("create_sketch", {"plane": "XY", "geometry": [rect(0, 0, 160, 100)], "name": "Floor"})
    call("flange", {"kind": "base", "profile": "Floor", "name": "Tray"})
    sheetmetal_relief._KEPT.clear()
    edges = {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}
    call("flange", {"kind": "edge", "edges": edges, "height": 20})
    _print(len(sheetmetal_relief._KEPT) == 1, "a tray's four corners share one relief")
    middle = body("Tray").Shape.CenterOfMass
    _near(middle.x, 80, 1e-6, "and are cut the same: the middle in x")
    _near(middle.y, 50, 1e-6, "and in y")
