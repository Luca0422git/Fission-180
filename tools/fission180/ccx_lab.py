# SPDX-License-Identifier: LGPL-2.1-or-later
"""Counts how often FreeCAD for Windows' CalculiX (ccx.exe) crashes, and what changes it.

CalculiX 2.22 on Windows now and then stops with 0xC0000005 on an input it solves the next time.
This solves the same inputs many times with one thing changed at a time, the ways taken in turn
so that a slow or busy machine is the same for all of them, and counts the crashes of each.

tools/fission180/windows_sim.sh --lab DIR OUT runs it:
  1. capture: the hand calculations once as always, every CalculiX input kept (in FreeCAD);
  2. replay:  those inputs solved again and again, started by FreeCAD's Python and at the same
     time by a plain Python (FISSION180_LAB_PARENT names which one).
Windows writes a small dump of each crash to OUT/dumps (windows_sim.sh asks it to).
"""

import collections
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

OUT = os.environ.get("FISSION180_LAB_OUT", ".")
INPUTS = os.path.join(OUT, "inputs")
NO_WINDOW = 0x08000000
DEFAULT_ERROR_MODE = 0x04000000


def _error_mode():
    try:
        import ctypes

        return ctypes.windll.kernel32.GetErrorMode()
    except Exception as exc:
        return str(exc)


def _write(name, data):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)


def capture():
    """The hand calculations as they always run, each input CalculiX gets kept (in OUT/inputs)
    with the exit code it ended with."""
    from fission180 import simulation as sim

    os.makedirs(INPUTS, exist_ok=True)
    started = []

    class Spy:
        def __getattr__(self, name):
            return getattr(subprocess, name)

        def Popen(self, command, **options):
            if "ccx" in os.path.basename(command[0]).lower():
                name = "%03d" % len(started)
                shutil.copyfile(
                    os.path.join(options["cwd"], command[-1] + ".inp"),
                    os.path.join(INPUTS, name + ".inp"),
                )
                process = subprocess.Popen(command, **options)
                started.append((name, process))
                return process
            return subprocess.Popen(command, **options)

    sim.subprocess = Spy()
    from Fission180Tests.headless import sim_benchmarks

    try:
        sim_benchmarks.main()
    finally:
        codes = {name: process.returncode for name, process in started}
        _write(
            "capture.json",
            {
                "ccx": sim._binary("ccx"),
                "codes": codes,
                "error_mode": _error_mode(),
                "path": os.environ.get("PATH"),
                "variables": sorted(os.environ),
            },
        )
        print("[Fission 180] lab capture: %s" % dict(collections.Counter(codes.values())))


def ways():
    """name -> (environment, Popen options, change of the input's text): "as is" is how Fission 180
    starts CalculiX, every other way changes one thing."""
    env = dict(os.environ)
    env["OMP_NUM_THREADS"] = "1"

    def but(**more):
        return dict(env, **more)

    folder = os.path.normcase(os.path.dirname(CCX))
    path = os.pathsep.join(
        p
        for p in env.get("PATH", "").split(os.pathsep)
        if p and os.path.normcase(os.path.abspath(p)) != folder
    )
    few = {k: v for k, v in env.items() if k.upper() in ("SYSTEMROOT", "TEMP", "TMP", "PATH")}
    few["OMP_NUM_THREADS"] = "1"
    null = {"stdin": subprocess.DEVNULL}
    return {
        "as is": (env, {}, None),
        "stdin closed": (env, null, None),
        "default error mode": (env, {"creationflags": NO_WINDOW | DEFAULT_ERROR_MODE}, None),
        "with a console": (env, {"creationflags": 0}, None),
        "PATH without FreeCAD": (but(PATH=path), {}, None),
        "few variables": (few, {}, None),
        "OPENBLAS_NUM_THREADS=1": (but(OPENBLAS_NUM_THREADS="1"), {}, None),
        "3 threads": (but(OMP_NUM_THREADS="3"), {}, None),
        "LF line ends": (env, {}, lambda data: data.replace(b"\r\n", b"\n")),
    }


def solve(data, env, options):
    """(exit code, solved, output) of CalculiX on one input, in a folder of its own as
    Fission 180 does it."""
    work = tempfile.mkdtemp(prefix="fission180_sim_")
    try:
        with open(os.path.join(work, "SimMesh.inp"), "wb") as handle:
            handle.write(data)
        given = {"creationflags": NO_WINDOW} if os.name == "nt" else {}
        given.update(options)
        process = subprocess.Popen(
            [CCX, "-i", "SimMesh"],
            cwd=work,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            **given,
        )
        out = process.communicate()[0]
        sizes = {
            ext: os.path.getsize(os.path.join(work, "SimMesh" + ext))
            for ext in (".frd", ".dat", ".sta", ".cvg")
            if os.path.exists(os.path.join(work, "SimMesh" + ext))
        }
        return process.returncode, b"Job finished" in out, out, sizes
    finally:
        shutil.rmtree(work, ignore_errors=True)


def replay():
    parent = os.environ.get("FISSION180_LAB_PARENT", "python")
    end = time.time() + 60.0 * float(os.environ.get("FISSION180_LAB_MINUTES", "20"))
    inputs = {}
    for path in sorted(glob.glob(os.path.join(INPUTS, "*.inp"))):
        with open(path, "rb") as handle:
            data = handle.read()
        if data not in inputs.values() and len(data) < 1500000:  # (the big ones take too long)
            inputs[os.path.basename(path)] = data
    only = [w for w in os.environ.get("FISSION180_LAB_WAYS", "").split(";") if w]
    chosen = {k: v for k, v in ways().items() if not only or k in only}
    count = {name: collections.Counter() for name in chosen}
    crashes, rounds = [], 0
    while time.time() < end:
        rounds += 1
        for which, data in inputs.items():
            for name, (env, options, change) in chosen.items():
                code, ok, out, sizes = solve(change(data) if change else data, env, options)
                count[name]["solved" if code == 0 and ok else "%#x" % (code & 0xFFFFFFFF)] += 1
                if code not in (0, 201) and len(crashes) < 200:
                    crashes.append(
                        [name, which, code, sizes, len(out), out[-200:].decode("utf-8", "replace")]
                    )
            if time.time() > end:
                break
    _write(
        "replay-%s.json" % parent,
        {
            "parent": sys.executable,
            "error_mode": _error_mode(),
            "inputs": len(inputs),
            "rounds": rounds,
            "count": count,
            "crashes": crashes,
        },
    )
    for name, found in count.items():
        print("[Fission 180] lab %s, %s: %s" % (parent, name, dict(found)))
    print("[Fission 180] lab %s crashed on: %s" % (parent, collections.Counter(c[1] for c in crashes)))


def _ccx():
    if os.environ.get("FISSION180_LAB_CCX"):
        return os.environ["FISSION180_LAB_CCX"]
    try:
        with open(os.path.join(OUT, "capture.json"), encoding="utf-8") as handle:
            return json.load(handle)["ccx"]
    except (OSError, ValueError, KeyError):
        return "ccx"


CCX = _ccx()

if __name__ == "__main__":
    replay()
