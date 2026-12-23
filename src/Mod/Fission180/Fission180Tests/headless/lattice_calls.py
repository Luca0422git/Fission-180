# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless calls of the lattice tool (runner.py runs SESSION after its own, so every tool of the
catalogue is called). A cube of 34 mm with a skin of 1 mm has room for exactly 4 x 4 x 4 Cross cells of 8 mm;
a cell of three round struts of radius 1 that meet in the middle holds 3 pi 8 - 8 sqrt(2) = 64.08 mm3, so
the part must weigh 34^3 - 32^3 + 64 x 64.08 = 10637.4 mm3. The finer checks: lattice_check.py.

    freecadcmd -c "from Fission180Tests.headless import lattice_calls as c; c.main()"

runs these calls alone."""

import math
import re

BY_HAND = 34**3 - 32**3 + 64 * (24 * math.pi - 8 * math.sqrt(2))


def _weighs(answer, run):
    found = re.search(r"closed \(watertight\), ([\d.]+) mm3", answer["text"])
    if not found:
        return "no closed body: %s" % answer["text"][:200]
    off = float(found.group(1)) / BY_HAND - 1.0
    return None if abs(off) < 0.005 else "%s mm3, by hand %.1f" % (found.group(1), BY_HAND)


SESSION = [
    {"tool": "new_design", "args": {"name": "Lattice cube"}},
    {"tool": "lattice", "args": {"body": "Nobody"}, "expect": "error"},
    {
        "tool": "primitive",
        "args": {"kind": "box", "length": 34, "width": 34, "height": 34, "name": "Cube"},
        "save": "lattice_cube",
    },
    {
        "tool": "lattice",
        "args": {"body": "Cube", "solidity": 30, "estimate": True},
        "contains": ["Nothing was made"],
    },
    {
        "tool": "lattice",
        "args": {
            "body": "Cube", "cell_shape": "cross", "cell_size": 8, "thickness": 2, "skin": 1,
            "refinement": "high", "name": "Light cube",
        },
        "check": _weighs,
    },
    {
        "tool": "lattice",
        "args": {"lattice": "Light cube", "cell_shape": "gyroid", "solidity": 25, "refinement": "low"},
        "contains": ["(asked: 25 %)", "closed (watertight)", "2 separate empty spaces, closed all round"],
    },
    {
        "tool": "lattice",
        "args": {"lattice": "Light cube", "blend": 0.6, "drain": {"diameter": 2.5}, "refinement": "low"},
        "contains": ["(asked: 25 %)", "closed (watertight)", "2 separate empty spaces, 2 drain holes of 2.5 mm"],
    },
    {
        "tool": "lattice",
        "args": {
            "lattice": "Light cube", "skin": 2, "refinement": "low",
            "open_faces": {"type": "plane", "normal": [0, 0, -1]},
        },
        "contains": ["closed (watertight)"],
    },
    {"tool": "lattice", "args": {"lattice": "Light cube", "skin": 17}, "expect": "error"},
    {  # the lattice follows its body, and the answer names it (not "No solid body yet")
        "tool": "edit_step",
        "args": {"step": "$lattice_cube", "set": {"length": 40}},
        "contains": ["Mesh bodies now", "Light cube", "40 x 34 x 34 mm"],
    },
]


def main():
    import tempfile

    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-headless-"))
    runner.run_session(run, SESSION, "")
    for r in run.results:
        print("[Fission 180] lattice calls", r["status"].upper(), r["label"], r["problems"])
    print("[Fission 180] lattice calls done", len(run.results))
