# SPDX-License-Identifier: LGPL-2.1-or-later
"""OpenSCAD files read as programs of the Code step (fission180/code_scad.py), run in real FreeCAD without a window
(by Fission180Tests/unit/test_code_freecad.py). Prints "code BAD <what>" for every failed check.

    freecadcmd -c "from Fission180Tests.headless import code_scad_check as c; c.main()"

The wanted numbers (fixtures/scad_reference.json) come from OpenSCAD itself, a program outside: record() runs it on every case
of fixtures/scad_cases.py with circles of very many corners, and writes down volume, box and middle of its STL file."""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCE = os.path.join(HERE, "fixtures", "scad_reference.json")
SMOOTH = "$fa = 1.5; $fs = 0.05;\n"


def solid_of(path):
    """(volume, low, high, middle) of an ASCII STL, triangle by triangle."""
    corners = []
    with open(path) as handle:
        for line in handle:
            said = line.split()
            if said[:1] == ["vertex"]:
                corners.append([float(v) for v in said[1:4]])
    volume, middle = 0.0, [0.0] * 3
    for i in range(0, len(corners), 3):
        a, b, c = corners[i:i + 3]
        part = (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
        volume += part
        for k in range(3):
            middle[k] += part * (a[k] + b[k] + c[k]) / 4.0
    return volume, [min(p[k] for p in corners) for k in range(3)], [max(p[k] for p in corners) for k in range(3)], [
        v / volume for v in middle]


def openscad(text, folder, name, seconds=60):
    path, out = os.path.join(folder, name + ".scad"), os.path.join(folder, name + ".stl")
    with open(path, "w") as handle:
        handle.write(text)
    run = subprocess.run(["openscad", "-o", out, path], capture_output=True, text=True, timeout=seconds)
    if run.returncode:
        raise RuntimeError(run.stderr[-300:])
    return solid_of(out)


def record():
    """Plain Python, where OpenSCAD is installed: python3 code_scad_check.py"""
    import concurrent.futures
    import tempfile

    sys.path.insert(0, os.path.join(HERE, "fixtures"))
    from scad_cases import CASES

    with tempfile.TemporaryDirectory() as folder, concurrent.futures.ThreadPoolExecutor(3) as pool:
        jobs = {name: pool.submit(openscad, SMOOTH + text, folder, "c%d" % i) for i, (name, text) in enumerate(CASES)}
        found = {name: [[round(float(v), 5) + 0.0 for v in (one if isinstance(one, list) else [one])]
                        for one in job.result()] for name, job in jobs.items()}
    with open(REFERENCE, "w") as handle:
        json.dump(found, handle, indent=0, sort_keys=True)
        handle.write("\n")


def compare(what, text, wanted, by=3e-3):
    from fission180 import code_run, code_scad
    from Fission180Tests.headless.code_check import ok, volume

    try:
        found = code_scad.translate(text, what)
    except code_scad.ScadError as exc:
        return ok(False, what, exc)
    result = code_run.run(found.program)
    if not ok(result.shape is not None, what, result.message + "\n" + found.program):
        return False
    shape = result.shape
    (size,), low, high, middle = wanted
    box = shape.optimalBoundingBox(False, False)
    mine = [volume(shape)]
    centre = [sum(s.Volume * s.CenterOfMass[k] for s in shape.Solids) / sum(s.Volume for s in shape.Solids) for k in range(3)]
    reach = max(b - a for a, b in zip(low, high))
    good = abs(mine[0] - size) <= by * size and all(abs(a - b) <= 4e-3 * reach for a, b in zip(
        [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax] + centre, low + high + middle))
    return ok(good, what, "%r, OpenSCAD %r\n%s" % (
        mine + [round(v, 4) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)] + centre, wanted, found.program))


def cases():
    from Fission180Tests.fixtures.scad_cases import CASES
    from Fission180Tests.headless.code_check import ok

    with open(REFERENCE) as handle:
        reference = json.load(handle)
    ok(sorted(reference) == sorted(name for name, _text in CASES), "every case has its reference")
    for name, text in CASES:
        compare("scad: " + name, text, reference[name])


def main(only=""):
    from Fission180Tests.headless.code_check import report

    report([("cases", cases)], only)


if __name__ == "__main__":
    record()
