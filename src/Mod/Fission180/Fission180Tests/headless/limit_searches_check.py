# SPDX-License-Identifier: LGPL-2.1-or-later
"""Many of the AI's searches for the largest value that fits (fission180/ai/value_fit.py:
"Largest radius that fits here: 5.00 mm") one after the other in ONE FreeCAD without a window.
Fission180Tests/unit/test_limit_searches_freecad.py runs it and reads how the process ended.

Why (2026-12-16): a helper reported that a second such search for fillet_sets ended a headless
FreeCAD at once, without a word and with exit code 0. It did not: the helper read FreeCAD's
output through `... 2>&1 | grep -v "^\\s*(.*%)"`. FreeCAD's console progress ("Recompute...",
then "(8 %)" steps ended by a carriage return, no newline) is written in 4 KB blocks, so the
line printed right after a search's many trial builds can land at the end of a progress line,
and that filter dropped the whole line; the exit code 0 was grep's, not FreeCAD's (lessons.md,
"Tests"). This check keeps the real behaviour proven: every search answers, the same number
each time, the design is left as it was, and the process runs on to its last line.

Checks (each "limit searches OK|BAD <what>", then "limit searches done <n> of <N> searches
(<m> checks)"):
  * a plate 100 x 100 x 5, its front top edge: fillet_sets Constant 20, Variable start 10,
    Chord Length 30 and a chamfer set 20, each twice in a row on the same design, then the AI's
    fillet 20 and chamfer 20: each refused with the largest that fits (5.00, 5.00, 7.07, 5.00,
    5.00, 5.00 mm), the second answer the same as the first;
  * a second plate in the same process: fillet_sets Variable start 10 again;
  * a block 60 x 40 x 10: draft 80 deg (63.4), press pull -30 (-9.99 mm), shell (closed)
    30 (4.99 mm), and on a 10 mm square on its top, extrude taper -40 deg (-9.4) and thin wall
    30 (4.99 mm);
  * a pipe's wall 3 on a 4 mm section (1.99 mm) and a torus's tube 40 on a 10 mm ring
    (9.99 mm);
  * after every refusal the design is as it was: the bodies' volumes and the Undo list.
FISSION180_LIMIT_CHECK_EXIT_AFTER=<k> (the unit test's own check that it would see the reported
fault): the process ends with os._exit(0) right after the k-th search, printing nothing.
"""

import os

import FreeCAD as App

_checks = {"n": 0, "searches": 0}

FRONT = {
    "type": "line",
    "parallel": [1, 0, 0],
    "at": [{"axis": "z", "value": "max"}, {"axis": "y", "value": "min"}],
    "count": 1,
}
TOP = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
SIDES4 = {"along": [0, 0, 1], "type": "plane", "count": 4}


def _print(ok, what):
    _checks["n"] += 1
    print("limit searches %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _host():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import headless

    return headless, headless.HeadlessHost(allow_overwrite=True)


def _setup(headless, host, calls):
    for tool, args in calls:
        answer = headless.call(tool, args, host)
        if answer["is_error"]:
            _print(False, "setup %s: %s" % (tool, answer["text"][:300]))
            return False
    return True


def _state():
    """(every body's volume, the Undo list) of the active design."""
    doc = App.ActiveDocument
    if doc is None:
        return None
    volumes = tuple(
        round(o.Shape.Volume, 6)
        for o in doc.Objects
        if o.TypeId == "PartDesign::Body" and not o.Shape.isNull()
    )
    return volumes, tuple(doc.UndoNames)


def _search(headless, host, label, tool, args, words):
    """One call whose value does not fit: refused with `words` (the largest that fits), the
    design left as it was. Returns the answer's text."""
    before = _state()
    answer = headless.call(tool, args, host)
    _checks["searches"] += 1
    text = answer["text"]
    _print(
        answer["is_error"] and words in text,
        "search %d, %s: refused with %r (%s)" % (_checks["searches"], label, words, text[:240]),
    )
    after = _state()
    _print(after == before, "search %d, %s: the design is as it was" % (_checks["searches"], label))
    stop = os.environ.get("FISSION180_LIMIT_CHECK_EXIT_AFTER")
    if stop and _checks["searches"] >= int(stop):
        os._exit(0)  # (the unit test's pretend fault: gone without a word, exit code 0)
    return text


def _twice(headless, host, label, tool, args, words):
    first = _search(headless, host, label, tool, args, words)
    second = _search(headless, host, label + " again", tool, args, words)
    _print(
        first == second,
        "%s: the second search on the same design answers as the first" % label,
    )


def _plate(headless, host, name):
    return _setup(
        headless,
        host,
        (
            ("new_design", {"name": name}),
            (
                "create_sketch",
                {"plane": "XY", "geometry": [{"rect": [0, 0, 100, 100]}], "name": "Outline"},
            ),
            ("extrude", {"profile": "Outline", "distance": 5}),
        ),
    )


def _block(headless, host, name):
    return _setup(
        headless,
        host,
        (
            ("new_design", {"name": name}),
            ("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]}),
            ("extrude", {"profile": "Sketch1", "distance": 10}),
        ),
    )


def _close_all():
    for doc in list(App.listDocuments().values()):
        App.closeDocument(doc.Name)


def case_plate():
    """The reported case: fillet_sets searched again and again on one design."""
    headless, host = _host()
    if not _plate(headless, host, "LimitPlate"):
        return
    _twice(
        headless,
        host,
        "fillet_sets Constant 20",
        "fillet_sets",
        {"sets": [{"edges": FRONT, "radius": 20}]},
        "Largest radius that fits here: 5.00 mm",
    )
    _twice(
        headless,
        host,
        "fillet_sets Variable start 10",
        "fillet_sets",
        {"sets": [{"edges": FRONT, "radius_type": "variable", "start": 10, "end": 1}]},
        "Largest start radius that fits here: 5.00 mm",
    )
    _twice(
        headless,
        host,
        "fillet_sets Chord Length 30",
        "fillet_sets",
        {"sets": [{"edges": FRONT, "radius_type": "chord", "chord": 30}]},
        "Largest chord length that fits here: 7.07 mm",
    )
    _twice(
        headless,
        host,
        "fillet_sets chamfer 20",
        "fillet_sets",
        {"kind": "chamfer", "sets": [{"edges": FRONT, "distance": 20}]},
        "Largest distance that fits here: 5.00 mm",
    )
    _search(
        headless,
        host,
        "fillet 20",
        "fillet",
        {"edges": FRONT, "radius": 20},
        "Largest radius that fits here: 5.00 mm",
    )
    _search(
        headless,
        host,
        "chamfer 20",
        "chamfer",
        {"edges": FRONT, "distance": 20},
        "Largest distance that fits here: 5.00 mm",
    )
    _close_all()


def case_second_plate():
    """Another design in the same process, after all the searches above."""
    headless, host = _host()
    if not _plate(headless, host, "LimitPlateTwo"):
        return
    _search(
        headless,
        host,
        "fillet_sets Variable start 10 on a second plate",
        "fillet_sets",
        {"sets": [{"edges": FRONT, "radius_type": "variable", "start": 10, "end": 1}]},
        "Largest start radius that fits here: 5.00 mm",
    )
    _close_all()


def case_block():
    """The other kinds of value the AI's tools search (value_fit.LIMITED)."""
    headless, host = _host()
    if not _block(headless, host, "LimitBlock"):
        return
    _search(
        headless,
        host,
        "draft 80 deg",
        "draft",
        {"plane": "XY", "faces": SIDES4, "angle": 80},
        "Largest angle that fits here: 63.4°",
    )
    _search(
        headless,
        host,
        "press pull -30",
        "press_pull",
        {"faces": TOP, "distance": -30},
        "Furthest distance that fits here: -9.99 mm",
    )
    _search(
        headless,
        host,
        "shell (closed) 30",
        "shell",
        {"body": True, "thickness": 30},
        "Largest thickness that fits here: 4.99 mm",
    )
    if not _setup(
        headless,
        host,
        (
            (
                "create_sketch",
                {
                    "plane": "XY",
                    "offset": 10,
                    "geometry": [{"rect": [5, 5, 15, 15]}],
                    "name": "Square",
                },
            ),
        ),
    ):
        return
    _search(
        headless,
        host,
        "extrude taper -40 deg",
        "extrude",
        {"profile": "Square", "distance": 30, "taper": -40},
        "Furthest taper angle that fits here: -9.4°",
    )
    _search(
        headless,
        host,
        "extrude thin wall 30",
        "extrude",
        {"profile": "Square", "distance": 10, "thin": {"thickness": 30}},
        "Largest wall thickness that fits here: 4.99 mm",
    )
    _close_all()


def case_pipe_torus():
    headless, host = _host()
    if not _setup(
        headless,
        host,
        (
            ("new_design", {"name": "LimitPipe"}),
            ("create_curve_sketch", {"plane": "XY", "curves": [{"line": [0, 0, 0, 40]}]}),
        ),
    ):
        return
    _search(
        headless,
        host,
        "pipe wall 3 on a 4 mm section",
        "pipe",
        {
            "path": {"sketch": "Sketch1", "edge": 1},
            "section_size": 4,
            "hollow": True,
            "thickness": 3,
        },
        "Largest wall thickness that fits here: 1.99 mm",
    )
    _close_all()
    if not _setup(headless, host, (("new_design", {"name": "LimitTorus"}),)):
        return
    _search(
        headless,
        host,
        "torus tube 40 on a 10 mm ring",
        "primitive",
        {
            "kind": "torus",
            "plane": "XY",
            "inner_diameter": 10,
            "torus_diameter": 40,
            "position": "center",
        },
        "Largest tube diameter that fits here: 9.99 mm",
    )
    _close_all()


CASES = (case_plate, case_second_plate, case_block, case_pipe_torus)
SEARCHES = 18  # the searches CASES make: the unit test counts that every one answered


def main():
    for case in CASES:
        try:
            case()
        except Exception as exc:  # a case that breaks is a failed check, not a crash
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
            _close_all()
    print(
        "limit searches done %d of %d searches (%d checks)"
        % (_checks["searches"], SEARCHES, _checks["n"]),
        flush=True,
    )


if __name__ == "__main__":
    main()
