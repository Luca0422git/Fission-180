# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless calls of import_partdown (runner.py runs SESSION after its own, so every tool of the catalogue is
called): sent as text in one and in several calls, a dry run, from a folder, into an open design, with the numbers
and the STEP file to compare with, and a line that cannot be converted. The volumes are worked out here by hand.

    freecadcmd -c "from Fission180Tests.headless import partdown_calls as c; c.main()"

runs these calls alone."""

import json
import math
import os
import re

TRAY = """partdown 2
part "Tray" {
  param hole_d: length = 5.2 in 4..8 "For the pin"
  sketch outline on xy { plate = rect(40, 20) - circle(d: hole_d) }
  body = extrude(outline, 4)
  frame hole = place(z: [0, 0, 1], origin: [0, 0, 4])
}
"""
PIN = """partdown 2
part "Pin" {
  param tall: length = 24
  sketch round on xy { edge = circle(d: 5) }
  body = extrude(round, tall)
  frame foot = place(z: [0, 0, 1], origin: [0, 0, 0])
}
"""
BOTH = """partdown 2
assembly "Tray with a pin" {
  use tray = part("tray.part")
  use pin = part("pin.part")
  joint turn = revolute(tray.hole, pin.foot, same_way: true)
}
"""
CAP = """partdown 2
part "Cap" {
  sketch round on xy { edge = circle(d: 8) }
  body = extrude(round, 3)
  soft = frobnicate(body, 2)
  sketch bore on xy(3) { edge = circle(d: 5) }
  opening = cut(bore, depth: 2)
}
"""
FILES = {"both.asm.txt": BOTH, "tray.part.txt": TRAY, "pin.part.txt": PIN}
TRAY_MM3 = 4 * (40 * 20 - math.pi * 2.6**2)
PIN_MM3 = math.pi * 2.5**2 * 24
EXPECTED = {
    "tray": {"volume_mm3": TRAY_MM3, "bbox_mm": [-20, -10, 0, 20, 10, 4], "faces": 7},
    "pin": {"volume_mm3": PIN_MM3, "bbox_mm": [-2.5, -2.5, 4, 2.5, 2.5, 28], "faces": 3},
}


def _files_on_disk(_answer, run):
    """The same design as a folder of the test's own (for the calls with a path)."""
    folder = os.path.join(run.folder, "tray")
    os.makedirs(folder, exist_ok=True)
    for name, text in FILES.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as out:
            out.write(text)
    with open(os.path.join(run.folder, "expected.json"), "w", encoding="utf-8") as out:
        json.dump(EXPECTED, out)
    with open(os.path.join(run.folder, "shopping.txt"), "w", encoding="utf-8") as out:
        out.write("Buy screws.\n")
    return None


def _batch(answer, run):
    found = re.search(r"batch '([^']+)'", answer["text"])
    if not found:
        return "no batch: %s" % answer["text"][:200]
    run.ids["partdown_batch"] = found.group(1)
    return _files_on_disk(answer, run)


def _solids(*wanted):
    """The bodies of the active design have these volumes, each of them valid."""

    def check(_answer, run):
        from fission180 import bodies

        found = sorted(b.Shape.Volume for b in bodies.solid_bodies(run.doc()))
        if len(found) != len(wanted):
            return "%d bodies, not %d" % (len(found), len(wanted))
        for got, want in zip(found, sorted(wanted)):
            if abs(got / want - 1) > 1e-6:
                return "%.6g mm3, by hand %.6g" % (got, want)
        return None

    return check


def _again(*wanted):
    """The bodies are as before, and the batch of a dry run is kept for the next call."""

    def check(answer, run):
        return _solids(*wanted)(answer, run) or _batch(answer, run)

    return check


SESSION = [
    {"tool": "import_partdown", "args": {}, "expect": "error", "contains": ["give files"]},
    {"tool": "import_partdown", "args": {"files": {"both.asm.txt": BOTH, "tray.part.txt": TRAY[:120]}, "more": True},
     "contains": ["Nothing was built yet", "tray.part"], "check": _batch},
    # (the second half of a long file goes on where the first stopped)
    {"tool": "import_partdown", "args": {"batch": "$partdown_batch", "dry_run": True,
                                         "files": {"tray.part.txt": TRAY[120:], "pin.part.txt": PIN}},
     "contains": ["Nothing was built.", '"parts":["Tray","Pin"]', '"parameters":["hole_d","tall"]']},
    {"tool": "import_partdown", "args": {"batch": "$partdown_batch", "expected": EXPECTED},
     "contains": ["Every part was built to its end", "2 of 2 parts agree", "2 parameters", "1 joint"],
     "check": _solids(TRAY_MM3, PIN_MM3)},
    {"tool": "import_partdown", "args": {"batch": "$partdown_batch"}, "expect": "error", "contains": ["send all of them"]},
    {"tool": "list_parameters", "args": {}, "contains": ["hole_d", "tall"]},
    {"tool": "check_design", "args": {}},
    {"tool": "export", "args": {"format": "step", "path": "{tmp}/tray.step"}},
    {"tool": "import_partdown", "args": {"path": "{tmp}/tray", "expected": "{tmp}/expected.json", "step_path": "{tmp}/tray.step"},
     "contains": ["2 of 2 parts agree"], "check": _solids(TRAY_MM3, PIN_MM3)},
    {"tool": "import_partdown", "args": {"files": {"pin.part": PIN}, "insert": True}, "save": "partdown_pin",
     "check": _solids(TRAY_MM3, PIN_MM3, PIN_MM3)},
    {"tool": "undo", "args": {}, "check": _solids(TRAY_MM3, PIN_MM3)},
    # its text changed: what the file changes comes in, what a hand changed stays, what both changed is asked
    {"tool": "import_partdown", "args": {"files": {"tray.part": TRAY, "pin.part": PIN}, "update": "design"},
     "contains": ["Nothing to update", "both.asm"]},
    {"tool": "set_parameter", "args": {"name": "tall", "value": "20"}},
    {"tool": "import_partdown", "args": {"files": {"pin.part": PIN.replace("24", "30"), "tray.part": TRAY.replace("40, 20", "44, 20")},
                                         "update": "design", "dry_run": True},
     "contains": ["Nothing was changed yet", '"asked":[{"id":"pin.part#tall value"', '"mine":"20 mm","file":"30 mm"', "44 mm"],
     "check": _again(TRAY_MM3, PIN_MM3 / 24 * 20)},
    {"tool": "import_partdown", "args": {"batch": "$partdown_batch", "update": "design"},
     "contains": ["1 change brought in", '"asked":[{"id":"pin.part#tall value"', "choices"],
     "check": _solids(TRAY_MM3 + 4 * 4 * 20, PIN_MM3 / 24 * 20)},
    {"tool": "import_partdown", "args": {"batch": "$partdown_batch", "update": "design", "choices": {"pin.part#nothing": "file"}},
     "expect": "error", "contains": ["nothing to choose"], "check": _solids(TRAY_MM3 + 4 * 4 * 20, PIN_MM3 / 24 * 20)},
    {"tool": "import_partdown", "args": {"batch": "$partdown_batch", "update": "design", "choices": {"pin.part#tall value": "file"}},
     "contains": ["1 change brought in"], "check": _solids(TRAY_MM3 + 4 * 4 * 20, PIN_MM3 / 24 * 30)},
    {"tool": "undo", "args": {}, "check": _solids(TRAY_MM3 + 4 * 4 * 20, PIN_MM3 / 24 * 20)},
    {"tool": "import_partdown", "args": {"files": {"cap.part": CAP}, "update": "design"}, "expect": "error",
     "contains": ["None of these files belongs to"]},
    {"tool": "import_partdown", "args": {"files": {"pin.part": PIN}, "update": "design", "insert": True}, "expect": "error",
     "contains": ["insert does not go with it"]},
    # what cannot be converted is said, and stops only its own part
    {"tool": "import_partdown", "args": {"files": {"cap.part": CAP}, "expected": {"cap": EXPECTED["pin"]}},
     "contains": ['"cannot_be_converted"', "frobnicate", '"line":5', '"unfinished":["Cap'],
     "check": _solids(math.pi * 16 * 3)},
    {"tool": "import_partdown", "args": {"path": "{tmp}/shopping.txt"}, "expect": "error", "contains": ["partdown 2"]},
    {"tool": "import_partdown", "args": {"path": "{tmp}/nowhere"}, "expect": "error"},
    {"tool": "import_partdown", "args": {"files": {"../pin.part": PIN}}, "expect": "error", "contains": ["design's own folder"]},
    {"tool": "import_partdown", "args": {"files": {"pin.part": PIN}, "expected": {"pin": {"volume_mm3": 3}}},
     "expect": "error", "contains": ["bbox_mm"]},
]  # fmt: skip


def main():
    import tempfile

    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-partdown-"))
    runner.run_session(run, SESSION, "")
    bad = [r for r in run.results if r["status"] != "pass" or r["newly_broken"]]
    for r in run.results:
        print("partdown %s %s %.1f s" % ("BAD" if r in bad else "OK", r["label"], r["seconds"]), flush=True)
    for r in bad:
        print("\npartdown why %s %s %s" % (r["label"], "; ".join(r["problems"])[:900], r["newly_broken"]), flush=True)
    print("\npartdown calls done %d" % len(run.results), flush=True)


if __name__ == "__main__":
    main()
