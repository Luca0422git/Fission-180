# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless calls of the FORM workspace's AI tools (runner.py runs SESSION after its own, so every
tool of the catalogue is called). A box of 60 x 40 x 20 mm is made twice as big: its volume must be
eight times what it was, whatever the smooth shape is. The finer checks: form_ai_check.py.

    freecadcmd -c "from Fission180Tests.headless import form_calls as c; c.main()"

runs these calls alone."""

import json

BEFORE = {}


def _numbers(answer):
    text = answer["text"]
    return json.loads(text[text.index("{") :])


def _box(answer, run):
    data = _numbers(answer)
    BEFORE["volume"] = data["volume"]
    size = [round(float(v), 3) for v in data["size"]]
    # rounder than a block, fuller than the egg shape inside it
    ok = data["closed"] and size == [60, 40, 20] and 25133 < data["volume"] < 48000
    return None if ok else "closed %s, size %s, volume %s" % (data["closed"], size, data["volume"])


def _twice(answer, run):
    data = _numbers(answer)
    times = data["volume"] / BEFORE.get("volume", 1.0)
    size = [round(float(v), 3) for v in data["size"]]
    ok = size == [120, 80, 40] and abs(times - 8) < 0.001
    return None if ok else "size %s, %s times the volume" % (size, times)


SESSION = [
    {"tool": "new_design", "args": {"name": "Pebble"}},
    {"tool": "edit_form", "args": {"edits": [{"do": "box"}]}, "expect": "error"},
    {
        "tool": "create_form",
        "args": {
            "name": "Pebble",
            "edits": [{"do": "box", "length": 60, "width": 40, "height": 20}],
        },
        "contains": ["60 x 40 x 20 mm"],
    },
    {"tool": "get_form", "check": _box},
    {
        "tool": "edit_form",
        "args": {
            "edits": [{"do": "move", "pick": {"faces": "all"}, "scale": 2, "about": [0, 0, 0]}]
        },
        "contains": ["120 x 80 x 40 mm"],
    },
    {"tool": "get_form", "check": _twice},
    {
        "tool": "edit_form",
        "args": {"edits": [{"do": "brush", "kind": "inflate", "path": [[0, 0, 20]], "size": 8}]},
        "expect": "error",
    },
    {
        "tool": "edit_form",
        "args": {
            "edits": [{"do": "brush", "kind": "grab", "path": [[0, 0, 20]], "size": 100, "by": [0, 0, 5]}]
        },
        "contains": ["to (60, 40, 45)"],
    },
]


def main():
    import tempfile

    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-headless-"))
    runner.run_session(run, SESSION, "")
    for r in run.results:
        print("[Fission 180] form calls", r["status"].upper(), r["label"], r["problems"])
