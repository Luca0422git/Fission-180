# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI agent building real parts and then changing them (the hunt of 2026-12-21), through the
tool layer the way an AI app's calls arrive (fission180/ai/headless.py). In real FreeCAD without
a window; run by Fission180Tests/unit/test_ai_agent_freecad.py. Prints "ai agent check BAD <what>"
for every failed check and "ai agent check done <n>" at the end. Volumes are worked out by hand.

enclosure  a parameter's name given as a value (extrude distance, shell thickness, a sketch's
           sizes and offset, a pattern's spacing, a fillet's radius) was worked out once and
           never followed the parameter, without a word
edits      edit_step with a number on a value that follows a parameter answered "No change:
           ... already has these values" and left it; with a formula: "could not convert
           string to float"
outlines   a polyline's level and upright sides were not held so: a dimension's new value
           tilted the whole L; an outline of segments, and a slot, came apart at the first
           dimension put on them, and their extrude failed
names      the first sketch of a new design lost its name; an extrude into the empty body
           lost the body's name; "Bodies now" gave the name from before the call's own
answers    a joint that turned a part upside down said "now at [0, 0, 0]"; a dimension did not
           say what is still free; a refusal listed 82 edge names; extrude refused a minus
           without naming flip; get_help knew no tool; Split Body took no construction plane
speed      every change measured every body exactly, twice, only to see whether it changed
units      set_parameter kept mm when deg was asked for, and refused "70 deg"; a parameter
           nothing uses changed without a hint; get_sketch listed a curve -2000
"""

import json
import math
import os

import FreeCAD as App

_count = [0]
_HOST = []


def _print(ok, what):
    _count[0] += 1
    print("ai agent check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def call(tool, args=None):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost())
    answer = headless.call(tool, args or {}, _HOST[0])
    return answer["text"], bool(answer["is_error"])


def do(tool, args=None):
    text, error = call(tool, args)
    _print(not error, "%s works: %s" % (tool, text[:200].replace("\n", " ")))
    return text


def data(tool, args=None):
    text, _error = call(tool, args)
    try:
        return json.loads(text[text.index("{") :])
    except ValueError:
        return {}


def volume(label):
    found = [
        o for o in App.ActiveDocument.Objects if o.Label == label and o.TypeId.endswith("::Body")
    ]
    return found[0].Shape.Volume if found and not found[0].Shape.isNull() else -1.0


def near(label, want, what, slack=0.01):
    got = volume(label)
    _print(abs(got - want) <= slack, "%s: %.3f mm3, by hand %.3f" % (what, got, want))


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for case in (
        case_enclosure,
        case_other_tools,
        case_angles_and_counts,
        case_edits,
        case_outlines,
        case_paths,
        case_names,
        case_units,
        case_answers,
        case_speed,
    ):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("ai agent check done %d" % _count[0], flush=True)


def _tray(length, width, height, wall):
    """An open box: the block less its hollow."""
    return length * width * height - (length - 2 * wall) * (width - 2 * wall) * (height - wall)


def case_enclosure():
    for name, value in (("box_l", 100), ("box_h", 30), ("wall", 2)):
        do("set_parameter", {"name": name, "value": value})
    outer = {"center_rect": [0, 0, "box_l", 60], "name": "outer"}
    do("create_sketch", {"plane": "XY", "geometry": [outer], "name": "Base outline"})
    do("extrude", {"profile": "Base outline", "distance": "box_h", "name": "Enclosure"})
    do("shell", {"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": "wall"})
    near("Enclosure", _tray(100, 60, 30, 2), "the shelled box")
    do("set_parameter", {"name": "box_h", "value": 40})
    do("set_parameter", {"name": "wall", "value": 3})
    do("set_parameter", {"name": "box_l", "value": 140})
    near("Enclosure", _tray(140, 60, 40, 3), "it follows its height, wall and length")

    posts = [
        {"circle": ["box_l/2 - 10", 20, "wall"], "name": "a"},
        {"circle": ["-(box_l/2 - 10)", 20, "wall"], "name": "b"},
    ]
    do("create_sketch", {"plane": "XY", "offset": "wall", "geometry": posts, "name": "Posts"})
    do("extrude", {"profile": "Posts", "distance": "box_h - wall - 5", "operation": "join"})
    posts_of = lambda wall, height: 2 * math.pi * wall**2 * (height - wall - 5)  # noqa: E731
    near("Enclosure", _tray(140, 60, 40, 3) + posts_of(3, 40), "with two posts")
    do("set_parameter", {"name": "wall", "value": 2})
    do("set_parameter", {"name": "box_l", "value": 120})
    near("Enclosure", _tray(120, 60, 40, 2) + posts_of(2, 40), "the posts follow too")
    sketch = App.ActiveDocument.getObject("Sketch2")
    _print(abs(sketch.Placement.Base.z - 2) < 1e-6, "the posts' sketch lies on the new floor")
    centres = sorted(round(g.Center.x, 3) for g in sketch.Geometry)
    _print(centres == [-50.0, 50.0], "the posts moved with the length: %s" % centres)

    # vents: a slot on the front, cut through the wall, in a row
    vent = {"slot": [-20, 10, -20, "box_h - 10", 3], "name": "vent"}
    do("create_sketch", {"plane": "XZ", "offset": "0 - 30", "geometry": [vent], "name": "Vent"})
    before = volume("Enclosure")
    do("extrude", {"profile": "Vent", "distance": "wall", "operation": "cut"})
    row = {"features": ["Extrude3"], "direction": "X", "quantity": 4, "distance": "wall * 3"}
    do("rectangular_pattern", dict(row, distribution="spacing"))
    one = lambda tall, wall: (3 * tall + math.pi * 1.5**2) * wall  # noqa: E731
    near("Enclosure", before - 4 * one(20, 2), "four vents")
    do("set_parameter", {"name": "box_h", "value": 50})
    near(
        "Enclosure",
        _tray(120, 60, 50, 2) + posts_of(2, 50) - 4 * one(30, 2),
        "the vents grow with the height",
    )
    broken = data("check_design").get("problems")
    _print(broken == [], "check_design finds nothing wrong: %s" % broken)
    for _step in range(3):
        do("undo")
    do("redo")
    do("redo")
    do("redo")
    near(
        "Enclosure",
        _tray(120, 60, 50, 2) + posts_of(2, 50) - 4 * one(30, 2),
        "the same after three Undos and Redos",
    )


def case_other_tools():
    """One tool of each way a value is kept: the step's own options, its sizes, its move."""
    do("set_parameter", {"name": "h", "value": 10})
    do("primitive", {"kind": "box", "length": 30, "width": 20, "height": "h", "name": "Block"})
    do("press_pull", {"faces": {"normal": [0, 0, 1], "count": 1}, "distance": "h/5"})
    near("Block", 30 * 20 * 12, "a box pulled up")
    at = {"face": {"normal": [0, 0, 1], "count": 1}, "at": [15, 10, 12]}
    do("hole", dict(at, diameter="h/2", depth="h/2"))
    near("Block", 30 * 20 * 12 - math.pi * 2.5**2 * 5, "a hole in it")
    do("set_parameter", {"name": "h", "value": 20})
    near("Block", 30 * 20 * 24 - math.pi * 5**2 * 10, "box, Press Pull and hole follow", 0.5)
    do("move_copy", {"bodies": ["Block"], "dx": "h", "copy": False})
    do("set_parameter", {"name": "h", "value": 16})
    body = [o for o in App.ActiveDocument.Objects if o.Label == "Block"][0]
    _print(abs(body.Shape.BoundBox.XMin - 16) < 1e-6, "the move follows: x %s" % body.Shape.BoundBox.XMin)
    # a value nothing can hold a formula for: said, not kept quiet
    pin = {"kind": "cylinder", "x": "h * 5", "diameter": "h", "height": 5, "name": "Pin"}
    text = do("primitive", dict(pin, operation="new_body"))
    _print("NOT following" in text and "x (h * 5" in text, "the answer says x does not follow")
    _print("diameter (" not in text, "... and nothing of the diameter, which does")
    text = do("primitive", dict(pin, x=0, y=90, diameter=4, name="Peg", operation="new_body"))
    _print("NOT following" not in text, "plain numbers: no such sentence")


def case_angles_and_counts():
    """The numbers that are no lengths: refused as "must be a number" until 2026-12-21."""
    do("set_parameter", {"name": "lean", "value": 45, "unit": "deg"})
    do("set_parameter", {"name": "n", "value": 4, "unit": ""})
    do("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 20, 20]}], "name": "R"})
    do("extrude", {"profile": "R", "distance": 5, "taper": "-lean", "name": "Hip"})
    near("Hip", (400 + 100 + 200) * 5 / 3.0, "a block tapered by a parameter")
    do("set_parameter", {"name": "lean", "value": 0})
    near("Hip", 2000, "... follows it")
    do("create_sketch", {"plane": "XY", "geometry": [{"circle": [60, 0, 5]}], "name": "C"})
    do("extrude", {"profile": "C", "distance": 10, "operation": "new_body", "name": "Pins"})
    ring = {"features": ["Extrude2"], "axis": "Z", "quantity": "n"}
    do("circular_pattern", ring)
    total = lambda: sum(  # noqa: E731
        o.Shape.Volume for o in App.ActiveDocument.Objects if o.TypeId.endswith("::Body")
    )
    one = math.pi * 25 * 10
    _print(abs(total() - 2000 - 4 * one) < 0.01, "four pins: %.2f" % total())
    do("set_parameter", {"name": "n", "value": 6})
    _print(abs(total() - 2000 - 6 * one) < 0.01, "six pins: %.2f" % total())
    text, error = call("circular_pattern", dict(ring, quantity="n / 4"))
    _print(error and "not a whole number (it is 1.5)" in text, "a part of a pin: %s" % text)
    text = do("rename", {"target": "n", "name": "pins"})
    names = [r["name"] for r in data("list_parameters").get("user", [])]
    _print("pins" in names and "n" not in names, "a parameter renamed: %s" % names)
    do("set_parameter", {"name": "pins", "value": 3})
    _print(abs(total() - 2000 - 3 * one) < 0.01, "... its formulas with it: %.2f" % total())
    text, error = call("plastic_rule", {"rule": "ABS"})
    _print(
        error and "Default (mm)" in text and "sf_" not in text, "the rules there are: %s" % text
    )
    text, error = call("sheet_metal_rule", {"rule": "Mine", "from": "Tin"})
    _print(error and "Steel (mm)" in text, "the sheet metal rules there are: %s" % text)


def case_edits():
    do("set_parameter", {"name": "h", "value": 10})
    do("set_parameter", {"name": "r", "value": 2})
    do("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 50, 40]}], "name": "Base"})
    do("extrude", {"profile": "Base", "distance": "h", "name": "Plate"})
    text = do("edit_step", {"step": "Extrude1", "set": {"distance": 25}})
    _print("No change" not in text, "a number replaces the formula: %s" % text[:80])
    near("Plate", 50 * 40 * 25, "the plate edited to 25")
    do("set_parameter", {"name": "h", "value": 12})
    near("Plate", 50 * 40 * 25, "... no longer follows h")
    do("edit_step", {"step": "Extrude1", "set": {"distance": "h * 3"}})
    near("Plate", 50 * 40 * 36, "edited to a formula")
    do("set_parameter", {"name": "h", "value": 5})
    near("Plate", 50 * 40 * 15, "... and follows it")
    text, error = call("edit_step", {"step": "Extrude1", "set": {"distance": "nosuch"}})
    _print(error and "no parameter named 'nosuch'" in text, "an unknown name is said: %s" % text)
    do("shell", {"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": "r"})
    do("edit_step", {"step": "Shell1", "set": {"thickness": 1}})
    near("Plate", _tray(50, 40, 15, 1), "the shell edited to 1")
    do("edit_step", {"step": "Shell1", "set": {"thickness": "r * 2"}})
    do("set_parameter", {"name": "r", "value": 1.5})
    near("Plate", _tray(50, 40, 15, 3), "... then to a formula")
    # the steps that keep their formulas with their own options
    box = {"kind": "box", "x": 100, "length": 10, "width": 10, "height": "h", "name": "Post"}
    do("primitive", dict(box, operation="new_body"))
    do("edit_step", {"step": "Primitive1", "set": {"height": 7}})
    near("Post", 700, "a box edited to a number")
    do("edit_step", {"step": "Primitive1", "set": {"height": "h * 4"}})
    do("set_parameter", {"name": "h", "value": 6})
    near("Post", 2400, "... and to a formula")


    # a number over a formula in the steps with a hidden section (their dialogs' code too: the
    # old formula put the old size back)
    do("set_parameter", {"name": "s", "value": 2})
    do("coil", {"diameter": 30, "height": 20, "pitch": 5, "section_size": "s", "x": 200,
                "operation": "new_body", "name": "Spring"})  # fmt: skip
    thin = volume("Spring")
    do("edit_step", {"step": "Coil1", "set": {"section_size": 3}})
    grown = volume("Spring") / thin
    _print(2.1 < grown < 2.35, "a coil's section 2 -> 3: %.2f times the wire" % grown)
    do("gear", {"module": 2, "teeth": 12, "thickness": 5, "hole": "s * 4", "x": 300,
                "operation": "new_body", "name": "Pinion"})  # fmt: skip
    before = volume("Pinion")
    do("edit_step", {"step": "Gear1", "set": {"hole": 5}})
    near("Pinion", before + math.pi * (16 - 6.25) * 5, "a gear's bore 8 -> 5", 0.1)


def case_outlines():
    do("set_parameter", {"name": "t", "value": 5})
    corners = [[0, 0], [60, 0], [60, 5], [5, 5], [5, 50], [0, 50]]
    do("create_sketch", {"plane": "XZ", "geometry": [{"polyline": corners}], "name": "L"})
    do("extrude", {"profile": "L", "distance": 40, "name": "Bracket"})
    for curve, size in ((1, "t"), (4, "t"), (0, 60), (5, 50)):
        given = {"value": size}
        do("sketch_dimension", dict(given, sketch="L", kind="distance", items=[{"curve": curve}]))
    do("set_parameter", {"name": "t", "value": 8})
    near("Bracket", (60 * 8 + 42 * 8) * 40, "an L gets thicker, its sides stay straight")
    box = [o for o in App.ActiveDocument.Objects if o.Label == "Bracket"][0].Shape.BoundBox
    _print(
        abs(box.XMin) < 1e-6 and abs(box.ZMin) < 1e-6 and abs(box.XMax - 60) < 1e-6,
        "... and its corner stays on the origin: x %s..%s z %s" % (box.XMin, box.XMax, box.ZMin),
    )
    do("new_design", {"name": "D"})
    chain = [
        {"line": [0, 0, 40, 0]},
        {"arc": [40, 10, 10, -90, 90]},
        {"line": [40, 20, 0, 20]},
        {"line": [0, 20, 0, 0]},
    ]
    do("create_sketch", {"plane": "XY", "geometry": [{"segments": chain}], "name": "D"})
    do("extrude", {"profile": "D", "distance": 10, "name": "Dee"})
    near("Dee", (800 + math.pi * 50) * 10, "a D of lines and an arc")
    one = {"sketch": "D", "kind": "distance", "items": [{"curve": 0}], "value": 60}
    text = do("sketch_dimension", one)
    _print("now fail" not in text, "a side made longer keeps the outline closed: %s" % text[-160:])
    do("new_design", {"name": "Slots"})
    slots = [{"slot": [0, 0, 30, 0, 10], "name": "s"}, {"slot": [0, 40, 30, 80, 10], "name": "r"}]
    do("create_sketch", {"plane": "XY", "geometry": slots, "name": "Slots"})
    do("extrude", {"profile": "Slots", "distance": 10, "name": "Link"})
    both = lambda a, w: (a * w + math.pi * w * w / 4 + 500 + math.pi * 25) * 10  # noqa: E731
    total = lambda: sum(  # noqa: E731
        o.Shape.Volume for o in App.ActiveDocument.Objects if o.TypeId.endswith("::Body")
    )
    _print(abs(total() - both(30, 10)) < 0.01, "two slots: %.3f" % total())
    do("set_sketch_dimension", {"sketch": "Slots", "constraint": "s.x2", "value": 60})
    do("set_sketch_dimension", {"sketch": "Slots", "constraint": "s.width", "value": 6})
    _print(abs(total() - both(60, 6)) < 0.01, "one longer and narrower: %.3f" % total())
    free = data("get_sketch", {"sketch": "Slots"}).get("degrees_of_freedom")
    _print(free == 0, "a slot is fully dimensioned: %s left" % free)


def case_paths():
    """A path of open curves: joined, and a pipe that cannot be built says so."""
    do("set_parameter", {"name": "od", "value": 12})
    path = [{"line": [0, 0, 0, 40]}, {"arc": [20, 40, 20, 90, 180]}, {"line": [20, 60, 60, 60]}]
    do("create_curve_sketch", {"plane": "XZ", "curves": path, "name": "Path"})
    pipe = {"path": {"sketch": "Path"}, "section_size": "od", "hollow": True, "name": "Tube"}
    text = do("pipe", dict(pipe, thickness="od / 6"))
    _print("NOT following" not in text, "a pipe follows, and is not said not to: %s" % text[-150:])
    # (a ring of 12 / 8 mm along 40 + a quarter of 2 pi 20 + 40)
    tube = lambda od, long: math.pi * (od**2 - (od * 2 / 3.0) ** 2) / 4 * long  # noqa: E731
    near("Tube", tube(12, 80 + math.pi * 10), "the pipe", 1.0)
    do("sketch_dimension", {"sketch": "Path", "kind": "distance", "items": [{"curve": 0}], "value": 50})
    sketch = App.ActiveDocument.getObject("Sketch1")
    long = sum(e.Length for e in sketch.Shape.Edges)
    first = sketch.Geometry[0]
    _print(abs(first.length() - 50) < 1e-6, "the path's first line is 50: %s" % first)
    _print(first.StartPoint.Length < 1e-6, "... and starts on the origin still")
    near("Tube", tube(12, long), "the pipe along the longer path", 1.0)
    kind = data("get_step", {"step": "Pipe1"}).get("kind")
    _print(kind == "sf_pipe", "a pipe is a pipe, no sweep: %s" % kind)
    do("edit_step", {"step": "Pipe1", "set": {"section_size": 15, "thickness": 2.5}})
    near("Tube", tube(15, long), "edited as a pipe", 1.0)
    # the path cut open: the pipe's hidden path fails, the pipe itself stays "valid"
    text = do("sketch_delete", {"sketch": "Path", "curves": [1]})
    _print("now fail" in text and "Pipe1" in text, "the pipe that broke is named: %s" % text)
    found = data("check_design")
    _print(found.get("failed_steps"), "check_design has it: %s" % found.get("problems"))
    _print("PipeSection" not in str(found.get("problems")), "... without its hidden helpers")


def case_names():
    do("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 9, 9]}], "name": "Tile outline"})
    labels = [s["label"] for s in data("get_design").get("sketches", [])]
    _print(labels == ["Tile outline"], "the first sketch has its name: %s" % labels)
    text = do("extrude", {"profile": "Tile outline", "distance": 2, "name": "Tile"})
    _print("Tile: 162 mm3" in text, "the body made has its name, also in the answer: %s" % text)
    do("create_sketch", {"plane": "XY", "geometry": [{"rect": [2, 2, 4, 4]}], "name": "Stud"})
    text = do("extrude", {"profile": "Stud", "distance": 5, "operation": "join", "name": "Peg"})
    _print("shown as 'Peg'" in text, "a name for no new body is the step's: %s" % text[-120:])
    text = do("extrude", {"profile": "Stud", "distance": 6, "operation": "join", "name": "Tile"})
    _print("No new body to call 'Tile'" in text, "... but not a name a body has: %s" % text[-120:])
    # the rule for real AIs: what the call needed (an empty body) is owed once it is a part
    from fission180.ai import naming

    App.closeDocument(App.ActiveDocument.Name)
    naming.FORCE = True
    try:
        rect = [{"rect": [0, 0, 9, 9]}]
        text = do("create_sketch", {"plane": "XY", "geometry": rect, "name": "Outline"})
        _print("Required next" not in text, "nothing owed for the empty body: %s" % text[-120:])
        text = do("extrude", {"profile": "Outline", "distance": 2})
        _print("Required next" in text and "id Body)" in text, "owed once it is a part")
        text, error = call("set_parameter", {"name": "a", "value": 1})
        _print(error and "id Body)" in text, "refused until then, with the id: %s" % text[:200])
        do("rename", {"target": "Body", "name": "Tile"})
        do("set_parameter", {"name": "a", "value": 1})
    finally:
        naming.FORCE = None


def case_units():
    def unit(name):
        rows = data("list_parameters").get("user", [])
        return next(((r["value"], r["unit"]) for r in rows if r["name"] == name), None)

    text = do("set_parameter", {"name": "angle", "value": 70})
    _print("in mm" in text and 'unit "deg"' in text, "an angle in mm is pointed out: %s" % text)
    text = do("set_parameter", {"name": "angle", "value": 70, "unit": "deg"})
    _print(unit("angle") == (70.0, "deg"), "the unit asked for: %s" % (unit("angle"),))
    do("set_parameter", {"name": "lean", "value": 5})
    do("set_parameter", {"name": "lean", "value": "20 deg"})
    _print(unit("lean") == (20.0, "deg"), "20 deg is an angle: %s" % (unit("lean"),))
    do("set_parameter", {"name": "wide", "value": 2, "unit": "in"})
    text = do("set_parameter", {"name": "wide", "value": "25.4 mm"})
    _print("wide is in inches" in text, "a value in mm leaves it in inches: %s" % text)
    do("set_parameter", {"name": "gap", "value": 1})
    text = do("set_parameter", {"name": "gap", "value": 2})
    _print("Nothing uses gap yet" in text, "a parameter nothing uses: %s" % text)
    text = do("create_sketch", {"plane": "XY", "geometry": [{"circle": [0, 0, "gap"], "name": "c"}]})
    text = do("set_parameter", {"name": "gap", "value": 3})
    _print("Nothing uses" not in text, "one a sketch uses: %s" % text)
    rows = data("get_sketch", {"sketch": "Sketch1"}).get("constraints", [])
    curves = [i["curve"] for r in rows for i in r.get("items", [])]
    _print(rows and min(curves) > -2000, "no curve -2000 in a constraint: %s" % curves)


def case_answers():
    do("new_component", {"label": "Base"})
    block = [{"center_rect": [0, 0, 60, 40]}, {"circle": [0, 0, 5]}]
    do("create_sketch", {"plane": "XY", "geometry": block, "name": "Block outline"})
    do("extrude", {"profile": "Block outline", "distance": 15, "name": "Block"})
    do("new_component", {"label": "Shaft"})
    do("create_sketch", {"plane": "XY", "geometry": [{"circle": [0, 0, 4.9]}], "name": "Round"})
    do("extrude", {"profile": "Round", "distance": 50, "name": "Rod"})
    foot = {"type": "circle", "at": {"axis": "z", "value": "min"}, "count": 1}
    joint = {"first": {"component": "Shaft", "edge": foot}}
    joint["second"] = {"component": "Base", "edge": foot}
    text = do("joint", dict(joint, type="revolute"))
    _print("turned 180 degrees" in text and "flip" in text, "the turn is said: %s" % text[:200])

    do("new_design", {"name": "Free"})
    corners = [[0, 0], [60, 0], [60, 5], [5, 5], [5, 50], [0, 50]]
    loose = {"plane": "XY", "geometry": [{"polyline": corners}], "name": "L", "dimensions": "none"}
    do("create_sketch", loose)
    left = []
    for curve, size in ((1, 5), (4, 5), (0, 60), (5, 50)):
        one = {"sketch": "L", "kind": "distance", "items": [{"curve": curve}], "value": size}
        left.append(do("sketch_dimension", one))
    _print("3 degrees of freedom left (curves still free:" in left[0], "3 left: %s" % left[0])
    _print("1 degree of freedom left" in left[2], "1 left: %s" % left[2])
    _print("fully constrained now" in left[3], "none left: %s" % left[3])

    do("new_design", {"name": "Minus"})
    do("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 20, 10]}], "name": "R"})
    do("set_parameter", {"name": "down", "value": 6})
    do("extrude", {"profile": "R", "distance": "-down", "name": "Slab"})
    box = lambda: [  # noqa: E731
        o for o in App.ActiveDocument.Objects if o.Label == "Slab"
    ][0].Shape.BoundBox
    _print((box().ZMin, box().ZMax) == (-6.0, 0.0), "a minus goes down: %s" % box())
    do("set_parameter", {"name": "down", "value": 8})
    _print((box().ZMin, box().ZMax) == (-8.0, 0.0), "... and follows: %s" % box())
    text, error = call("extrude", {"profile": "R", "distance": -3, "direction": "symmetric"})
    _print(error and "one_side only" in text, "a minus both ways is refused: %s" % text)
    do("construct_plane", {"preset": "OffsetPlane", "refs": [{"plane": "XY"}], "distance": -3})
    do("split_body", {"body": "Slab", "tool": {"construct": "Plane1"}, "name": "Lower"})
    halves = sorted((round(volume("Slab"), 3), round(volume("Lower"), 3)))
    _print(halves == [600.0, 1000.0], "split at the construction plane: %s" % halves)

    text = do("get_help", {"topic": "split_body"})
    _print("construct" in text and "body (required)" in text, "help for one tool")
    _print(do("get_help", {"tool": "extrude"}).startswith("extrude ("), "... named as tool")
    text, error = call("get_help", {"topic": "selector"})
    _print(error and "did you mean selectors?" in text, "a topic nearly right: %s" % text[:120])
    text, error = call("plan_approach", {"goal": "a box"})
    _print(not error and "(Read goal as request.)" in text, "the one missing argument: %s" % text)


def _exact_measuring(mass_exact):
    """How often solids are cut to measure them exactly: once when FreeCAD's own number was
    right (it was twice), and only the free-form faces of a solid with few of them; not at all where
    volume_exact can read the faces (since 2026-12-23)."""
    import FreeCAD as App
    import Part

    cuts = []
    real = mass_exact._split

    def split(shape, count):
        cuts.append((shape.ShapeType, count))
        return real(shape, count)

    mass_exact._split = split
    try:
        gear = [o for o in App.ActiveDocument.Objects if o.Label == "Gear"][0].Shape
        exact = mass_exact.volume(gear)
        _print(cuts in ([], [("Solid", 4)]), "a gear is cut once at most to measure it: %s" % cuts)
        _print(abs(exact - gear.Volume) < 1e-6 * exact, "the gear's volume: %.9g" % exact)
        del cuts[:]
        # (a spring: its wire is one long spline face, its ends are flat)
        helix = Part.makeHelix(4, 16, 8)
        ring = Part.Wire(Part.makeCircle(1, App.Vector(8, 0, 0), App.Vector(0, 1, 0)))
        spring = Part.Wire(helix).makePipeShell([ring], True, True).Solids[0]
        exact = mass_exact.volume(spring)
        faces = [c for c in cuts if c[0] == "Face"]
        _print(faces == cuts, "at most a spring's free-form faces are cut: %s" % cuts)
        # (a round wire of 1 mm radius, 4 turns of 8 mm radius: section x way, Pappus)
        wire = math.pi * 4 * 2 * math.pi * 8
        _print(abs(exact - wire) < 1e-6 * wire, "the spring's volume: %.9g, %.9g" % (exact, wire))
        area = mass_exact.area(spring)
        _print(abs(area - 2 * wire - 2 * math.pi) < 5e-3 * area, "the spring's area: %.9g" % area)
    finally:
        mass_exact._split = real


def case_speed():
    """Counted, not timed: the exact measuring (mass_exact) of a gear nothing changed."""
    from fission180 import mass_exact

    gear = {"module": 2, "teeth": 20, "thickness": 10, "hole": 10, "name": "Gear"}
    do("gear", dict(gear, operation="new_body"))
    counted = []
    real = mass_exact._converged

    def converged(*args):
        counted.append(1)
        return real(*args)

    mass_exact._converged = converged
    try:
        rect = [{"rect": [100, 0, 110, 10]}]
        do("create_sketch", {"plane": "XY", "geometry": rect, "name": "Key outline"})
        key = {"profile": "Key outline", "distance": 5, "operation": "new_body", "name": "Key"}
        do("extrude", key)
    finally:
        mass_exact._converged = real
    _print(not counted, "a key beside a gear: the gear is not measured again (%d)" % len(counted))
    from fission180 import timeline_ops

    reads = []
    snapshot = timeline_ops.snapshot
    timeline_ops.snapshot = lambda *args, **kwargs: reads.append(1) or snapshot(*args, **kwargs)
    try:
        rect = [{"rect": [100, 20, 110, 30]}]
        do("create_sketch", {"plane": "XY", "geometry": rect, "name": "Pin outline"})
    finally:
        timeline_ops.snapshot = snapshot
    _print(len(reads) <= 5, "one sketch reads the timeline %d times (7 before)" % len(reads))
    _exact_measuring(mass_exact)
    do("activate", {"target": "Gear"})
    text, error = call("chamfer", {"edges": TOP_ROUND, "distance": 1})
    _print(error and " more. Narrow it" in text and len(text) < 700, "a short refusal: %s" % text)


TOP_ROUND = {"type": "circle", "at": {"axis": "z", "value": "max"}, "count": 1}
