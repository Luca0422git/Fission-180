# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a bug hunt on the AI tools found (a beginner's requests driven through the tool layer
the way an AI app's calls arrive, fission180/ai/headless.py), each case the call that showed it.
In real FreeCAD without a window; run by Fission180Tests/unit/test_ai_hunt_freecad.py. Prints
"ai hunt check BAD <what>" for every failed check and "ai hunt check done <n>" at the end.

1. A refused call whose search for "the largest value that fits" makes a new body (a gear, a
   new-body extrude): every try after the first used the deleted body, so the search said the
   largest hole of a gear was 0.01 mm (33 mm fits).
2. A selector that picks another number of edges than asked, a selector of measure that picks
   nothing, a formula with a parameter that does not exist: plain refusals, not logged as
   Fission 180's own warnings, and they say what to do (query_geometry, list_parameters).
3. A body a Combine used up (gone from the design since 0.1.0-beta.4.5.x) was still taken by
   the AI's body tools: a second Combine of it added a step that did nothing.
4. Hardware: a place that picks several rims says how many and what to do; a nut asked in
   another size onto a screw takes the screw's size and the answer says so.
5. Drawings: a pick far from every element took the nearest one anyway (a dimension on an
   edge nobody asked for); a missing view or dimension pointed to get_design (get_drawing
   lists them); a detail view's missing parent was called a missing "drawing".
6. Sketch dimensions: a radius on a line was refused as "does not fit the other constraints"
   (it is a line); a dimension a size already has points to set_sketch_dimension.
7. Press Pull: a flat face pushed in through the whole part left a sliver of a drafted side
   and said "Done"; it is refused, the furthest that fits found.
"""

import os
import re

import FreeCAD as App

_count = [0]
_warnings = []


def _print(ok, what):
    _count[0] += 1
    print("ai hunt check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    import fission180

    keep = fission180._remember

    def remember(kind, msg):
        if kind == "WARNING":
            _warnings.append(msg)
        return keep(kind, msg)

    fission180._remember = remember
    try:
        for case in (
            case_largest_after_new_body,
            case_refusals_are_answers,
            case_used_up_body,
            case_hardware,
            case_drawing_picks,
            case_sketch_dimensions,
            case_press_pull_through,
        ):
            try:
                case()
            except Exception as exc:
                import traceback

                traceback.print_exc()
                _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
            for name in list(App.listDocuments()):
                App.closeDocument(name)
    finally:
        fission180._remember = keep
    print("ai hunt check done %d" % _count[0], flush=True)


_HOST = []


def call(tool, args=None):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost())
    del _warnings[:]
    answer = headless.call(tool, args or {}, _HOST[0])
    return answer["text"], bool(answer["is_error"]), list(_warnings)


def _done(text, error, what):
    _print(not error, "%s is done: %s" % (what, text[:160]))


def case_largest_after_new_body():
    call("new_design", {"name": "Gears"})
    _done(*call("gear", {"module": 2, "teeth": 20, "thickness": 10, "hole": 8})[:2], "a first gear")
    text, error, _w = call(
        "gear", {"module": 2, "teeth": 20, "thickness": 10, "hole": 60, "x": 200}
    )
    found = re.search(r"Largest bore diameter that fits here: ([0-9.]+) mm", text)
    _print(
        error and found is not None,
        "a gear's hole too big is refused with the largest: %s" % text[-160:],
    )
    _print(
        found is not None and abs(float(found.group(1)) - 33.0) < 0.05,
        "... the largest is 33 mm, as on a design with no gear yet (was 0.01: %s)"
        % (found.group(1) if found else None),
    )
    _done(
        *call("gear", {"module": 2, "teeth": 20, "thickness": 10, "hole": 33, "x": 200})[:2],
        "that largest hole",
    )


def case_refusals_are_answers():
    call("new_design", {"name": "Plate"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    text, error, warned = call(
        "fillet", {"edges": {"type": "line", "parallel": [0, 0, 1], "count": 2}, "radius": 1}
    )
    _print(
        error and "picked 4 edges, expected 2" in text,
        "a fillet's selector of 4 edges for 2: %s" % text[:120],
    )
    _print(not warned, "... a refusal, not a warning of Fission 180's: %s" % warned)
    _print(
        "Narrow it to 2" in text and "count 4" in text and "query_geometry" in text,
        "... it says how to fix it: %s" % text[-200:],
    )
    text, error, warned = call("fillet", {"edges": {"type": "circle", "radius": 99}, "radius": 1})
    _print(
        error and "query_geometry" in text,
        "a fillet's selector that picks nothing says why: %s" % text[-160:],
    )
    text, error, warned = call(
        "measure",
        {"a": {"face": {"normal": [0, 0, 1], "count": 1, "at": {"axis": "z", "value": 7}}}},
    )
    _print(
        error and "Nothing on the part matches it" in text,
        "measure: a face selector that picks nothing: %s" % text[-160:],
    )
    _print(
        not warned,
        "... a refusal, not a warning (it went to the executor's catch-all): %s" % warned,
    )
    text, error, warned = call("set_parameter", {"name": "u", "value": "nosuch * 2"})
    _print(
        error and "list_parameters" in text,
        "a formula with an unknown parameter points to list_parameters: %s" % text,
    )
    _print(not warned, "... a refusal, not a warning: %s" % warned)
    text, error, warned = call("set_parameter", {"name": "loop", "value": "loop + 1"})
    _print(
        error and not warned,
        "a parameter worked out from itself: a refusal, not a warning: %s" % warned,
    )
    text, error, _w = call("delete_step", {"step": "Extrude1"})
    _print(
        error and "did you mean steps?" in text,
        "step for steps: the right name is suggested: %s" % text,
    )


def case_used_up_body():
    from fission180 import timeline_ops

    call("new_design", {"name": "Box"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [-40, -25, 40, 25]}]})
    call("extrude", {"profile": "Sketch1", "distance": 30})
    call("new_body", {"label": "Lid"})
    call("create_sketch", {"plane": "XY", "offset": 30, "geometry": [{"rect": [-40, -25, 40, 25]}]})
    call("extrude", {"profile": "Sketch2", "distance": 3})
    _done(
        *call("combine", {"target": "Extrude2", "tools": ["Extrude1"]})[:2],
        "a combine of the box into the lid",
    )
    doc = App.ActiveDocument
    steps = len(timeline_ops.timeline(doc).items)
    text, error, warned = call("combine", {"target": "Extrude2", "tools": ["Extrude1"]})
    _print(
        error and "used it up" in text,
        "the used-up box is no tool of a second combine: %s" % text[:200],
    )
    _print(not warned, "... a refusal, not a warning: %s" % warned)
    _print(len(timeline_ops.timeline(doc).items) == steps, "... no step was added")
    text, error, _w = call("move_copy", {"bodies": ["Extrude1"], "move_type": "translate", "dx": 5})
    _print(error and "used it up" in text, "... nor moved: %s" % text[:160])
    _done(
        *call("move_copy", {"bodies": ["Extrude2"], "move_type": "translate", "dx": 5})[:2],
        "the lid moved",
    )


def case_hardware():
    call("new_design", {"name": "Plate"})
    call(
        "create_sketch",
        {
            "plane": "XY",
            "geometry": [
                {"rect": [0, 0, 60, 40]},
                {"circle": [15, 20, 3.4]},
                {"circle": [45, 20, 3.4]},
            ],
        },
    )
    call("extrude", {"profile": "Sketch1", "distance": 8})
    text, error, warned = call(
        "insert_hardware",
        {"standard": "iso4762", "size": "6", "length": 20,
         "edge": {"type": "circle", "at": {"axis": "z", "value": "max"}}},
    )  # fmt: skip
    _print(
        error and "picks 2 edges" in text and "similar: true" in text and "count 2" not in text,
        "a screw's rim selector of two rims says so, and what to do: %s" % text[:260],
    )
    _print(not warned, "... a refusal, not a warning: %s" % warned)
    _done(*call(
        "insert_hardware",
        {
            "standard": "iso4762",
            "size": "6",
            "length": 20,
            "edge": {
                "type": "circle",
                "count": 1,
                "at": [{"axis": "z", "value": "max"}, {"axis": "x", "value": 15}],
            },
        },
        )[:2],  # fmt: skip
        "a screw in one hole",
    )
    text, error, _w = call(
        "insert_hardware", {"standard": "iso4032", "size": "8", "onto": "Hardware"}
    )
    _print(
        not error and "Size 6, not 8" in text,
        "an M8 nut asked onto the M6 screw: M6, and said: %s" % text[-200:],
    )
    text, error, _w = call(
        "insert_hardware", {"standard": "iso4032", "size": "6", "onto": "Hardware", "stack": "head"}
    )
    _print(
        error and "is no washer" in text,
        "a nut given stack head is refused (it landed on the other nut): %s" % text,
    )
    text, _error, _w = call("check_design", {})
    _print('"ok":true' in text, "the screw and the nut stand apart: %s" % text[:200])


def case_drawing_picks():
    call("new_design", {"name": "Drawn"})
    call(
        "create_sketch",
        {
            "plane": "XY",
            "geometry": [
                {"rect": [-40, -20, 40, 20]},
                {"circle": [-20, 0, 5]},
                {"circle": [20, 0, 5]},
            ],
        },
    )
    call("extrude", {"profile": "Sketch1", "distance": 10})
    _done(*call("create_drawing", {"base_view": "Top"})[:2], "a drawing")
    text, error, _w = call(
        "add_drawing_dimension",
        {
            "view": "BaseView",
            "picks": [{"kind": "line", "near": [-400, 0]}, {"kind": "line", "near": [40, 0]}],
        },
    )
    _print(
        error and "nothing is near [-400, 0]" in text,
        "a pick 360 mm from every line is refused: %s" % text,
    )
    text, error, _w = call(
        "add_drawing_dimension",
        {
            "view": "BaseView",
            "picks": [{"kind": "line", "near": [-38, 0]}, {"kind": "line", "near": [41, 2]}],
        },
    )
    _print(
        not error and "DistanceX" in text,
        "picks a little off the lines still work: %s" % text[:120],
    )
    text, error, _w = call(
        "add_drawing_dimension",
        {"view": "BaseView", "picks": [{"kind": "circle", "near": [20, 0]}]},
    )
    _print(
        not error and "Diameter" in text,
        "a circle picked at its centre still works: %s" % text[:120],
    )
    text, error, _w = call(
        "add_drawing_dimension", {"view": "NoView", "picks": [{"kind": "line", "near": [-40, 0]}]}
    )
    _print(
        error and "get_drawing lists them" in text,
        "a missing view points to get_drawing: %s" % text,
    )
    text, error, _w = call(
        "add_drawing_view", {"kind": "detail", "parent": "NoView", "center": [20, 0], "radius": 8}
    )
    _print(
        error and "There is no drawing view called 'NoView'" in text,
        "a detail view's missing parent is a view: %s" % text,
    )
    text, error, _w = call(
        "edit_drawing_dimension",
        {"dimensions": ["DimensionX"], "tolerance": "symmetric", "upper": 0.1},
    )
    _print(
        error and "get_drawing lists them" in text,
        "a missing dimension points to get_drawing: %s" % text,
    )


def case_sketch_dimensions():
    call("new_design", {"name": "Sketchy"})
    call(
        "create_sketch",
        {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 30]}, {"circle": [30, 15, 5]}]},
    )
    text, error, _w = call(
        "sketch_dimension",
        {"sketch": "Sketch1", "kind": "radius", "items": [{"curve": 0}], "value": 5},
    )
    _print(error and "Curve 0 is a line" in text, "a radius on a line says it is a line: %s" % text)
    text, error, _w = call(
        "sketch_dimension",
        {"sketch": "Sketch1", "kind": "distance", "items": [{"curve": 4}], "value": 5},
    )
    _print(
        error and "Curve 4 is a circle" in text,
        "a length of a circle says it is a circle: %s" % text,
    )
    text, error, _w = call(
        "sketch_dimension",
        {"sketch": "Sketch1", "kind": "distance_x", "items": [{"curve": 0}], "value": 70},
    )
    _print(
        error and "set_sketch_dimension" in text,
        "a size a dimension sets already points to set_sketch_dimension: %s" % text,
    )
    call("create_curve_sketch", {"plane": "XY", "offset": 5, "curves": [{"line": [0, 0, 10, 0]}]})
    _done(
        *call(
            "sketch_dimension",
            {"sketch": "Sketch2", "kind": "distance", "items": [{"curve": 0}], "value": 15},
        )[:2],
        "a line's length still goes in",
    )


def case_press_pull_through():
    call("new_design", {"name": "Pushed"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 30]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    call("draft", {"faces": {"normal": [1, 0, 0], "count": 1}, "angle": 5, "plane": "XY"})
    body = App.ActiveDocument.getObject("Body")
    volume = body.Shape.Volume
    text, error, warned = call(
        "press_pull", {"faces": {"normal": [0, 0, 1], "count": 1}, "distance": -500}
    )
    _print(
        error and "goes through the whole part" in text,
        "a push of 500 mm into a 10 mm plate is refused: %s" % text[:220],
    )
    _print(
        "Furthest distance that fits here: -9.99" in text,
        "... with the furthest that fits: %s" % text[-200:],
    )
    _print(
        abs(body.Shape.Volume - volume) < 1e-6, "... the plate is as it was (was a 0.9 mm sliver)"
    )
    _print(not warned, "... a refusal, not a warning: %s" % warned)
    text, error, _w = call(
        "press_pull", {"faces": {"normal": [0, 0, 1], "count": 1}, "distance": -9}
    )
    _print(
        not error and abs(body.Shape.Volume - volume / 10.0) < 0.05 * volume,
        "a push of 9 mm still works: %s" % text[:160],
    )
