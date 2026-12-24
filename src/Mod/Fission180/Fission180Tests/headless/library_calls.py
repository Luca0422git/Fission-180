# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless calls of the AI tool of INSERT > My Library (runner.py runs SESSION after its own, so every tool of the catalogue is
called). The library is a folder of the run's own (runner.Run). The finer checks: my_library_check.py.

    freecadcmd -c "from Fission180Tests.headless import library_calls as c; c.main()"

runs these calls alone."""

SESSION = [
    {"tool": "new_design", "args": {"name": "Bracket"}},
    {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "length": 30, "width": 20, "height": 5}},
    {"tool": "my_library", "args": {"action": "search", "search": "foot plate"}, "contains": ['"parts":[]']},
    {
        "tool": "my_library",
        "args": {"action": "add", "component": "Body1", "name": "Foot plate", "category": "Brackets/Small", "number": "FP-30"},
        "contains": ["Foot plate", "Brackets/Small", "not changed"],
    },
    {"tool": "export", "args": {"format": "step", "path": "{tmp}/foot_plate.step"}},
    {"tool": "my_library", "args": {"action": "add", "path": "{tmp}/foot_plate.step", "name": "Foot plate copy"}, "contains": ["foot_plate.step"]},
    {"tool": "my_library", "args": {"action": "add", "path": "{tmp}/not_there.step"}, "expect": "error"},
    {"tool": "new_design", "args": {"name": "Robot"}},
    {"tool": "my_library", "args": {"action": "search", "search": "fp-30"}, "contains": ["Foot plate"]},
    {"tool": "my_library", "args": {"action": "insert", "part": "FP-30", "at": [100, 0, 0]}, "contains": ["Foot plate", "[100, 0, 0] to [130, 20, 5]"]},
    {"tool": "my_library", "args": {"action": "insert", "part": "Foot"}, "expect": "error", "contains": ["Foot plate"]},
]


def main():
    import tempfile

    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-headless-"))
    runner.run_session(run, SESSION, "")
    for r in run.results:
        print("[Fission 180] library calls", r["status"].upper(), r["label"], r["problems"])
