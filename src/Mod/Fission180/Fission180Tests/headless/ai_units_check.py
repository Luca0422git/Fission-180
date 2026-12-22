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
    try:
        case_inch_design()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "case_inch_design raised %s: %s" % (type(exc).__name__, exc))
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    print("ai units check done %d" % _count[0], flush=True)


def case_inch_design():
    text, error = call("new_design", {"name": "Bracket", "units": "in"})
    _print(not error and "(units: in)" in text, "new_design in inches says so: %s" % text)
    from fission180 import design_units

    _print(design_units.length_unit(App.ActiveDocument) == "in", "... the design is in inches: %s" % App.ActiveDocument.UnitSystem)
    _print(_design().get("design_units") == "in", "get_design says the design is in inches")

    # a 2 x 1 inch rectangle given as texts with units, extruded 1 1/2 in
    text, error = call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 50.8, 25.4]}]})
    _print(not error, "a sketch: %s" % text[:120])
    text, error = call("extrude", {"profile": "Sketch1", "distance": "1 1/2 in"})
    box = _box("Body1")
    _print(not error and abs(box.ZLength - 38.1) < 1e-6, "extrude 1 1/2 in is 38.1 mm tall: %s / %s" % (box.ZLength, text[:200]))
    _print(
        re.search(r"Body1: [\d.]+ mm3, 50\.8 x 25\.4 x 38\.1 mm \(3 in3, 2 x 1 x 1\.5 in\)", text) is not None,
        "... the answer gives the size in inches too: %s" % text[-200:],
    )

    # a fillet of 1/8 in round the top: about 0.02 in3 off (6 in of edge, (1 - pi/4) r2 each)
    text, error = call("fillet", {"edges": {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}, "radius": "1/8 in"})
    found = re.search(r"Body1: [^(]*\(([\d.]+) in3", text)
    _print(
        not error and found is not None and 2.975 < float(found.group(1)) < 2.985,
        "a fillet of 1/8 in takes about 0.02 in3 off: %s" % text[-200:],
    )

    # a length text with no unit is in the design's units: 1/2 -> half an inch
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [100, 0, 125.4, 25.4]}]})
    text, error = call("extrude", {"profile": "Sketch2", "distance": "1/2", "operation": "new_body"})
    box = _box("Body2")
    _print(not error and abs(box.ZLength - 12.7) < 1e-6, "a text with no unit is in inches: %s / %s" % (box.ZLength, text[:200]))

    # a plain number stays millimetres
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [200, 0, 225.4, 25.4]}]})
    text, error = call("extrude", {"profile": "Sketch3", "distance": 10, "operation": "new_body"})
    box = _box("Body3")
    _print(not error and abs(box.ZLength - 10) < 1e-6, "a plain number is millimetres: %s" % box.ZLength)

    # metric text in an inch design
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [300, 0, 325.4, 25.4]}]})
    text, error = call("extrude", {"profile": "Sketch4", "distance": "20 mm", "operation": "new_body"})
    box = _box("Body4")
    _print(not error and abs(box.ZLength - 20) < 1e-6, "20 mm in an inch design is 20 mm: %s" % box.ZLength)

    # words that are no length
    count = len(App.ActiveDocument.Objects)
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [400, 0, 425.4, 25.4]}]})
    count = len(App.ActiveDocument.Objects)
    text, error = call("extrude", {"profile": "Sketch5", "distance": "a bit", "operation": "new_body"})
    _print(error and "distance" in text, "a distance in words is refused with the reason: %s" % text)
    _print(len(App.ActiveDocument.Objects) == count, "... and nothing is built")

    # a metric design keeps mm answers only
    call("new_design", {"name": "Metric", "units": "mm"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
    text, error = call("extrude", {"profile": "Sketch1", "distance": "1 in"})
    _print(not error and "x 25.4 mm from (0, 0, 0)." in text and " in3" not in text, "a mm design answers in mm only: %s" % text[-160:])
    _print(_design().get("design_units") == "mm", "get_design says mm")
