# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI building in inches (the units hunt), through the tool layer the way an AI app's calls
arrive (fission180/ai/headless.py). In real FreeCAD without a window; run by
Fission180Tests/unit/test_ai_units_freecad.py. Prints "ai units check BAD <what>" for every
failed check and "ai units check done <n>" at the end.

1. new_design takes the design's units (there was no way for an AI to start an inch design).
2. A length given as text with a unit or a fraction ("1 1/2 in", "3/4 in", "20 mm") is read
   as the person would type it; a length text with no unit is in the design's units; a plain
   number stays millimetres (every tool's numbers are, as before).
3. get_design says the design's units; the answers give the sizes in them too.
4. Words that are no length are refused with the reason, and nothing is built.
5. What a fresh reader who built a part in inches ran into (2026-12-22): list_parameters and
   get_design say what the person reads ("4 in"); several parameters with one unit in one call; a
   comment on a parameter that exists; the units of the open design; measure's words, and
   query_geometry / check_design say the person's unit; "Nothing uses X yet" once.
"""

import json
import os
import re

import FreeCAD as App

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("ai units check %s %s" % ("ok" if ok else "BAD", what), flush=True)


_HOST = []


def call(tool, args=None):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost())
    answer = headless.call(tool, args or {}, _HOST[0])
    return answer["text"], bool(answer["is_error"])


def _design():
    text, _e = call("get_design")
    return json.loads(text)


def _box(label):
    body = [o for o in App.ActiveDocument.Objects if o.Label == label][0]
    return body.Shape.BoundBox


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for case in (case_inch_design, case_reader):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    print("ai units check done %d" % _count[0], flush=True)


def case_inch_design():
    text, error = call("new_design", {"name": "Bracket", "units": "in"})
    _print(not error and "(units: in)" in text, "new_design in inches says so: %s" % text)
    from fission180 import design_units

    _print(
        design_units.length_unit(App.ActiveDocument) == "in",
        "... the design is in inches: %s" % App.ActiveDocument.UnitSystem,
    )
    _print(_design().get("design_units") == "in", "get_design says the design is in inches")

    # a 2 x 1 inch rectangle given as texts with units, extruded 1 1/2 in
    text, error = call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 50.8, 25.4]}]})
    _print(not error, "a sketch: %s" % text[:120])
    text, error = call("extrude", {"profile": "Sketch1", "distance": "1 1/2 in"})
    box = _box("Body1")
    _print(
        not error and abs(box.ZLength - 38.1) < 1e-6,
        "extrude 1 1/2 in is 38.1 mm tall: %s / %s" % (box.ZLength, text[:200]),
    )
    _print(
        re.search(r"Body1: [\d.]+ mm3, 50\.8 x 25\.4 x 38\.1 mm \(3 in3, 2 x 1 x 1\.5 in\)", text)
        is not None,
        "... the answer gives the size in inches too: %s" % text[-200:],
    )

    # a fillet of 1/8 in round the top: about 0.02 in3 off (6 in of edge, (1 - pi/4) r2 each)
    text, error = call(
        "fillet",
        {
            "edges": {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4},
            "radius": "1/8 in",
        },
    )
    found = re.search(r"Body1: [^(]*\(([\d.]+) in3", text)
    _print(
        not error and found is not None and 2.975 < float(found.group(1)) < 2.985,
        "a fillet of 1/8 in takes about 0.02 in3 off: %s" % text[-200:],
    )

    # a length text with no unit is in the design's units: 1/2 -> half an inch
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [100, 0, 125.4, 25.4]}]})
    text, error = call(
        "extrude", {"profile": "Sketch2", "distance": "1/2", "operation": "new_body"}
    )
    box = _box("Body2")
    _print(
        not error and abs(box.ZLength - 12.7) < 1e-6,
        "a text with no unit is in inches: %s / %s" % (box.ZLength, text[:200]),
    )

    # a plain number stays millimetres
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [200, 0, 225.4, 25.4]}]})
    text, error = call("extrude", {"profile": "Sketch3", "distance": 10, "operation": "new_body"})
    box = _box("Body3")
    _print(
        not error and abs(box.ZLength - 10) < 1e-6,
        "a plain number is millimetres: %s" % box.ZLength,
    )

    # metric text in an inch design
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [300, 0, 325.4, 25.4]}]})
    text, error = call(
        "extrude", {"profile": "Sketch4", "distance": "20 mm", "operation": "new_body"}
    )
    box = _box("Body4")
    _print(
        not error and abs(box.ZLength - 20) < 1e-6,
        "20 mm in an inch design is 20 mm: %s" % box.ZLength,
    )

    # words that are no length
    count = len(App.ActiveDocument.Objects)
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [400, 0, 425.4, 25.4]}]})
    count = len(App.ActiveDocument.Objects)
    text, error = call(
        "extrude", {"profile": "Sketch5", "distance": "a bit", "operation": "new_body"}
    )
    _print(
        error and "distance" in text, "a distance in words is refused with the reason: %s" % text
    )
    _print(len(App.ActiveDocument.Objects) == count, "... and nothing is built")

    # a metric design keeps mm answers only
    call("new_design", {"name": "Metric"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
    text, error = call("extrude", {"profile": "Sketch1", "distance": "1 in"})
    _print(
        not error and "x 25.4 mm from (0, 0, 0)." in text and " in3" not in text,
        "a mm design answers in mm only: %s" % text[-160:],
    )
    _print(_design().get("design_units") == "mm", "get_design says mm")
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [50, 0, 60, 10]}]})
    dimension = {"sketch": "Sketch2", "kind": "distance_x", "items": [{"curve": 0}], "value": 12}
    text, _error = call("sketch_dimension", dimension)
    _print(" in." not in text and " mm" in text, "after an inch design its texts are in mm: %s" % text)


def case_reader():
    call("new_design", {"name": "Shelf", "units": "in"})
    many = {"width": 4, "depth": "2 1/2", "gap": "width / 8", "lean": "5 deg", "edge": "3 mm"}
    text, error = call("set_parameter", {"parameters": many, "unit": "in"})
    said = "width = 4 in (101.6 mm), depth = 2.5 in (63.5 mm), gap = 0.5 in (12.7 mm)"
    _print(not error and said in text, "several parameters in inches in one call: %s" % text)
    out = json.loads(call("list_parameters")[0])
    rows = {row["name"]: row for row in out["user"]}
    _print(
        [rows[n]["value"] for n in many] == [101.6, 63.5, 12.7, 5.0, 3.0],
        "... their values in mm and degrees: %s" % rows,
    )
    _print(
        [rows[n].get("shown") for n in ("width", "gap", "lean")] == ["4 in", "0.5 in", None],
        "list_parameters says what the person reads: %s" % rows,
    )
    _print(
        out.get("person_unit") == "in (mm / 25.4)", "... and in what: %s" % out.get("person_unit")
    )
    rows = {row["name"]: row for row in _design()["parameters"]}
    _print(rows["depth"].get("shown") == "2.5 in", "get_design too: %s" % rows["depth"])

    text, error = call("set_parameter", {"name": "width", "value": 4, "comment": "the shelf"})
    row = json.loads(call("list_parameters")[0])["user"][0]
    _print(not error and row["comment"] == "the shelf", "a comment on one that exists: %s" % row)
    text, error = call("set_parameter", {"parameters": {"a": 1}, "comment": "x"})
    _print(error and "comment cannot go with parameters" in text, "the refusal names it: %s" % text)
    text, error = call("set_parameter", {"name": "hole_d", "value": "1/4"})
    _print("hole_d = 0.25 in (6.35 mm)" in text, "a text without a unit is in inches: %s" % text)
    text, error = call("set_parameter", {"name": "metric", "value": 5})
    _print("metric is in mm." in text, "a number without a unit stays mm: %s" % text)

    # the four set again in one run, then two of them used: one note, for the other two
    steps = [
        {"tool": "set_parameter", "args": {"name": n, "value": v, "unit": "in"}}
        for n, v in (("width", 5), ("depth", 3), ("gap", 0.25), ("hole_d", 0.5))
    ]
    rect = [{"rect": [0, 0, "width", "depth"]}]
    steps.append({"tool": "create_sketch", "args": {"plane": "XY", "geometry": rect}})
    text, error = call("run_steps", {"steps": steps})
    _print(
        not error and text.count("Nothing uses") == 1 and "Nothing uses gap, hole_d yet" in text,
        "'Nothing uses' is said once: %s" % text,
    )
    text, error = call("extrude", {"profile": "Sketch1", "distance": "1/2"})
    _print("(7.5 in3, 5 x 3 x 0.5 in)" in text, "the part: %s" % text[-200:])

    text, _e = call("query_geometry", {"element": "edges", "select": {"parallel": [1, 0, 0]}})
    found = json.loads(text[text.index("{") :])
    _print(found.get("person_unit") == "in (mm / 25.4)", "query_geometry: %s" % text[:80])
    pick = {"edge": found["elements"][0]["ref"]}
    text, _e = call("measure", {"a": pick})
    _print("length 127 mm (5 in)" in text, "measure says the person's number: %s" % text[:200])
    text, _e = call("check_design")
    _print("person_unit" in text, "check_design: %s" % text)
    text, _e = call("check_print")
    _print("person_unit" in text, "check_print: %s" % text[-200:])

    # whole numbers of inches given as texts, in a point, a selector and a step's value (they
    # were read as mm: "1" was 1 mm beside "1 1/2", which was 38.1)
    top = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "1/2"}, "count": 1}
    text, error = call(
        "hole", {"face": top, "at": ["1", "1 1/2", "1/2"], "diameter": "1/4", "through_all": True}
    )
    _print("x 22.225 to 28.575, y 34.925 to 41.275" in text, "a hole at 1, 1 1/2 in: %s" % text)
    text, error = call(
        "set_model_parameter", {"step": "Extrude1", "label": "Distance", "value": "2"}
    )
    _print("Extrude1 Distance = 50.8." in text, "a step's value given as '2': %s" % text)

    text, error = call("design_units", {"units": "mm"})
    _print(not error and _design()["design_units"] == "mm", "the design's units changed: %s" % text)
    text, _e = call("check_design")
    _print("person_unit" not in text, "a design in mm says nothing more")

    # a design in mm made while one in inches was the last used (no window: FreeCAD's own unit
    # stayed inches, and the answer said "1.97 in")
    call("design_units", {"units": "in"})
    call("new_design", {"name": "Metric"})
    corner = [{"polyline": [[0, 0], [50, 0], [50, 30]]}]
    call("create_sketch", {"plane": "XY", "geometry": corner})
    text, error = call(
        "set_sketch_dimension", {"sketch": "Sketch1", "constraint": "g0.width", "value": 60}
    )
    _print("60.00 mm" in text, "a design in mm after one in inches: %s" % text)
