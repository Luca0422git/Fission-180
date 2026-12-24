#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Our circuit simulation (fission180/ecad/spice.py) beside ngspice's, circuit by circuit.

    FISSION180_KICAD_DIR=... python3 tools/fission180/ecad/compare_spice.py [name ...]

ngspice is the library that comes with the unpacked KiCad (get_kicad.sh); it runs in a process of its own, only for this
check. Nothing of it is part of Fission 180. The circuits: spice_decks/*.cir; the first analysis of each is compared."""

import ctypes
import json
import math
import os
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "src/Mod/Fission180"))


def ngspice(deck, version="10"):
    """{name: [value]} of the first analysis, worked out by ngspice."""
    base = pathlib.Path(os.environ["FISSION180_KICAD_DIR"])
    root = next(path for path in sorted(base.iterdir()) if path.name.startswith(version))
    folders = [root / "usr/lib/x86_64-linux-gnu", root / "lib/x86_64-linux-gnu"]
    environment = dict(os.environ, SPICE_LIB_DIR=str(root / "usr/share/ngspice"), SPICE_SCRIPTS="/nonexistent")
    library = next(folders[0].glob("libngspice.so*"))
    done = subprocess.run(
        [sys.executable, __file__, "--inside", str(library)], input=deck, capture_output=True, text=True, timeout=60, env=environment
    )
    if not done.stdout.startswith("{"):
        raise RuntimeError((done.stdout + done.stderr)[-1500:])
    return json.loads(done.stdout)


def inside(library):
    """The other process: loads the library, runs the deck of the standard input, prints the curves."""
    folder = pathlib.Path(library).parent
    kept, waiting = [], sorted(folder.glob("libgomp.so.1")) + sorted(folder.glob("libfftw3.so.3"))
    for one in waiting:
        try:
            kept.append(ctypes.CDLL(str(one), ctypes.RTLD_GLOBAL))
        except OSError:
            pass
    ng = ctypes.CDLL(library)
    said = []
    text_call = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    end_call = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
    hear = text_call(lambda text, _i, _p: said.append(text.decode(errors="replace")) or 0)
    end = end_call(lambda *_a: 0)
    ng.ngSpice_Init(hear, hear, end, None, None, None, None)
    lines = ["* deck"] + sys.stdin.read().splitlines() + [".end"]
    array = (ctypes.c_char_p * (len(lines) + 1))(*[line.encode() for line in lines], None)
    ng.ngSpice_Circ(array)
    ng.ngSpice_Command(b"run")

    class Complex(ctypes.Structure):
        _fields_ = [("re", ctypes.c_double), ("im", ctypes.c_double)]

    class Vector(ctypes.Structure):
        _fields_ = [
            ("name", ctypes.c_char_p),
            ("type", ctypes.c_int),
            ("flags", ctypes.c_short),
            ("real", ctypes.POINTER(ctypes.c_double)),
            ("complex", ctypes.POINTER(Complex)),
            ("length", ctypes.c_int),
        ]

    ng.ngSpice_CurPlot.restype = ctypes.c_char_p
    ng.ngSpice_AllVecs.restype = ctypes.POINTER(ctypes.c_char_p)
    ng.ngGet_Vec_Info.restype = ctypes.POINTER(Vector)
    plot = ng.ngSpice_CurPlot()
    names, index, out = ng.ngSpice_AllVecs(plot), 0, {}
    while names[index]:
        vector = ng.ngGet_Vec_Info(plot + b"." + names[index]).contents
        if vector.real:
            out[names[index].decode()] = [vector.real[i] for i in range(vector.length)]
        else:
            out[names[index].decode()] = [[vector.complex[i].re, vector.complex[i].im] for i in range(vector.length)]
        index += 1
    print(json.dumps(out) if plot != b"const" and len(out) > 1 else "\n".join(said))


def _ours_name(name):
    if name.endswith("#branch"):
        return "i(%s)" % name[: -len("#branch")]
    return "v(%s)" % name


def with_library(deck):
    """The line ".fission NE555 DIP-8" becomes the model text of that part of our library: the decks compare what people get."""
    from fission180.ecad import parts

    ours = {part.name: part for part in parts.library().parts}
    return "\n".join(ours[line.split(None, 1)[1].strip()].spice["card"] if line.lower().startswith(".fission") else line for line in deck.splitlines())


def compare(deck):
    """(rows, seconds ours, seconds ngspice): rows = [(curve, largest difference, its size, share)]."""
    from fission180.ecad import spice

    begun = time.time()
    circuit = spice.parse(deck)
    ours = spice.run(circuit, *circuit.analyses[0])
    middle = time.time()
    theirs = ngspice(deck)
    done = time.time()
    axis = next((name for name in ("time", "frequency", "v-sweep", "i-sweep") if name in theirs), "")
    rows = []
    over = theirs.pop(axis, [0.0])
    over = [one[0] if isinstance(one, list) else one for one in over]
    for name, curve in theirs.items():
        mine = _ours_name(name)
        if mine not in ours.values:
            continue
        curve = [complex(*one) if isinstance(one, list) else one for one in curve]
        size = max(map(abs, curve)) or 1e-30
        if not ours.x:
            off = abs(curve[-1] - ours[mine][0])
        else:
            # as an area, so that an edge which comes a moment later counts by how much later it is
            total = span = 0.0
            for (x1, y1), (x2, y2) in zip(zip(over, curve), zip(over[1:], curve[1:])):
                step = math.log(x2 / x1) if axis == "frequency" else x2 - x1
                total += abs((y1 + y2) / 2 - ours.at(mine, (x1 + x2) / 2 if axis != "frequency" else math.sqrt(x1 * x2))) * step
                span += step
            off = total / span
        rows.append((mine, off, size, off / size))
    return rows, middle - begun, done - middle


def main():
    if sys.argv[1:2] == ["--inside"]:
        return inside(sys.argv[2])
    wanted, bad = sys.argv[1:], 0
    for path in sorted((HERE / "spice_decks").glob("*.cir")):
        if wanted and path.stem not in wanted:
            continue
        try:
            rows, mine, theirs = compare(with_library(path.read_text()))
        except Exception as problem:  # noqa: BLE001 (each circuit is to be told of)
            print("%-14s FAILED: %s" % (path.stem, problem))
            bad += 1
            continue
        small = [row for row in rows if not (row[0].startswith("i(") and row[2] < 1e-7 or row[2] < 1e-6 and row[1] < 1e-6)]
        if "* only the outer nets" in path.read_text():
            small = [row for row in small if "." not in row[0]]
        worst = max(small, key=lambda row: row[3])
        state = "same" if worst[3] < 0.01 else "DIFFERS"
        bad += state != "same"
        print("%-14s %-8s worst %s: %.3g of %.3g (%.2f %%), %d curves, ours %.2f s" % (path.stem, state, worst[0], worst[1], worst[2], 100 * worst[3], len(rows), mine))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
