# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless calls of code_part (runner.py runs SESSION after its own, so every tool of the catalogue is
called). The strip is w x 40 x 6 mm with n holes of 5 mm: 6 (40 w - n 6.25 pi) mm3. The finer checks: code_check.py.

    freecadcmd -c "from Fission180Tests.headless import code_calls as c; c.main()"

runs these calls alone."""

import math
import re

STRIP = """w = param("width", 60, "mm")
n = param("holes", 4)
part = box(w, 40, 6)
part -= cylinder(5, 6).move(x=-w / 2 + 6).repeat(n, x=(w - 12) / (n - 1))
make(part)"""


LID = """w, d, h = body("Strip").size()
make(box(w + 8, d + 8, 2).move(z=h))"""


def _strip(width, holes, less=0.0):
    wanted = 6 * (40 * width - holes * 6.25 * math.pi) - less

    def check(answer, _run):
        found = re.search(r"Strip: ([\d.]+) mm3", answer["text"])
        if not found:
            return "no volume: %s" % answer["text"][:300]
        off = float(found.group(1)) / wanted - 1.0
        return None if abs(off) < 1e-5 else "%s mm3, by hand %.1f" % (found.group(1), wanted)

    return check


def _tied(answer, run):
    return "said as if it were not tied" if "of its own" in answer["text"] else _strip(80, 5)(answer, run)


RING = 6 * math.pi * 2.25 * 6  # six holes of 3 mm through 6 mm
SESSION = [
    {"tool": "new_design", "args": {"name": "Code"}},
    {"tool": "get_help", "args": {"topic": "code"}, "contains": ["repeat_round", "make("]},
    {"tool": "code_part", "args": {"code": "part = box(1, 2, 3)\nmake(prat)"}, "expect": "error",
     "contains": ["line 2", "Did you mean part"]},
    {"tool": "code_part", "args": {"code": "import os\nmake(box(1, 2, 3))"}, "expect": "error", "contains": ["line 1"]},
    {"tool": "code_part", "args": {"code": STRIP, "check": True}, "contains": ["Nothing was made"]},
    {"tool": "code_part", "args": {"code": STRIP, "name": "Strip"}, "save": "code_strip", "check": _strip(60, 4)},
    {"tool": "set_parameter", "args": {"name": "code_len", "value": 50}},
    {"tool": "code_part", "args": {"step": "$code_strip", "values": {"width": "2 * code_len", "holes": 6}},
     "check": _strip(100, 6)},
    {"tool": "code_part", "args": {"step": "$code_strip", "values": {"wide": 3}}, "expect": "error",
     "contains": ["width"]},
    {"tool": "set_parameter", "args": {"name": "code_len", "value": 40}},
    {"tool": "get_step", "args": {"step": "$code_strip"}, "contains": ['"kind":"code"', "repeat(n", "2 * code_len"]},
    {"tool": "list_parameters", "args": {}, "contains": ["width", "holes"]},
    {"tool": "set_model_parameter", "args": {"step": "$code_strip", "label": "holes", "value": 5},
     "check": _strip(80, 5)},
    {"tool": "code_part", "args": {"code": "make(cylinder(3, 40).move(y=10).repeat_round(6))", "operation": "cut",
                                   "body": "Strip", "name": "Ring of holes"}, "check": _strip(80, 5, RING)},
    {"tool": "code_part", "args": {"code": "make(cylinder(3, 40).move(y=100))", "operation": "cut"}, "expect": "error"},
    {"tool": "undo", "args": {}},
    {"tool": "code_part", "args": {"step": "$code_strip", "values": {"holes": 4}}, "check": _strip(80, 4)},
    # a program that looks at the strip (60 x 40 x 6): a lid 4 mm wider all round; it follows, and says what is not there
    {"tool": "code_part", "args": {"code": "make(body('Strap'))"}, "expect": "error", "contains": ["Strap", "Strip"]},
    {"tool": "code_part", "args": {"code": LID, "name": "Lid"}, "save": "code_lid",
     "contains": ["It looks at body Strip", "88 x 48 x 2 mm"]},
    {"tool": "code_part", "args": {"step": "$code_strip", "values": {"width": 100}}, "check": _strip(100, 4)},
    {"tool": "get_step", "args": {"step": "$code_lid"}, "contains": ["looks_at", "body Strip"]},
    {"tool": "physical_properties", "args": {}, "contains": ["10368"]},  # (108 x 48 x 2)
    {"tool": "code_part", "args": {"step": "$code_strip", "values": {"width": 80}}, "check": _strip(80, 4)},
    # an OpenSCAD file: 20 x 20 x 5 with a hole of 4 mm; hull is not read, and said
    {"tool": "code_part", "args": {"scad": "difference() { cube([20, 20, 5]); translate([10, 10, -1]) cylinder(h=7, d=4); "
                                           "hull() cube(1); }", "name": "Tile", "save_as": "Test tile"},
     "contains": ["1937.17 mm3", "line 1: hull", "Saved as Test tile"]},
    {"tool": "code_part", "args": {"scad": "cube([1, 2, 3)"}, "expect": "error", "contains": ["line 1", "OpenSCAD"]},
    {"tool": "code_part", "args": {"saved": "Test tile", "check": True}, "contains": ["1937.17 mm3"]},
    {"tool": "code_part", "args": {"saved": "No such"}, "expect": "error", "contains": ["Test tile"]},
    {"tool": "undo", "args": {}},
    # a parameter called as a value of the program is another thing: said, with how to tie them; tied, it drives it
    {"tool": "set_parameter", "args": {"name": "holes", "value": 3, "unit": ""},
     "contains": ["a value of its own called holes (4)", "ties them together"]},
    {"tool": "code_part", "args": {"step": "$code_strip", "values": {"holes": "holes"}}, "check": _strip(80, 3)},
    {"tool": "set_parameter", "args": {"name": "holes", "value": 5, "unit": ""}, "check": _tied},
]


def main():
    import tempfile

    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-code-"))
    runner.run_session(run, SESSION, "")
    bad = [r for r in run.results if r["status"] != "pass"]
    for r in bad:
        print("\ncode BAD %s %s" % (r["label"], "; ".join(r["problems"])[:500]), flush=True)
    print("\ncode done %d" % len(run.results), flush=True)


if __name__ == "__main__":
    main()
