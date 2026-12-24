# SPDX-License-Identifier: LGPL-2.1-or-later
"""What CalculiX makes of an event's cards, against formulas: the rules of simulation_event_core.py
(plan, dynamic_step, speed_cards, energies) on small decks written here, without a study and without
Gmsh, both of the solver's ways. When a case of sim_event_check.py is off, this tells whether the solver
or Fission 180 around it is. The numbers behind the rules:
docs/fission180/dev/research/calculix-dynamics.md. About a minute.

Prints "| case | formula | CalculiX | off |" rows, "event solver BAD <what>" for what is wrong and "event
solver done <n>". EVENT_SOLVER_ONLY="fall wall" runs only those; EVENT_SOLVER_MORE=1 also the slow ones."""

import itertools
import math
import os
import shutil
import subprocess
import tempfile
import traceback

import numpy as np

from fission180 import simulation_event_core as event
from fission180 import simulation_io as sio

E, RHO = 210000.0, 7850.0  # MPa, kg/m3; Poisson's ratio 0: one dimension
C = event.wave_speed(E, RHO)
CASES, MORE = [], []
FACES = ((0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0))
MIDDLES = ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))


def case(function):
    CASES.append(function)
    return function


def slow(function):
    MORE.append(function)
    return function


def bad(text):
    print("\nevent solver BAD %s" % text, flush=True)


def check(name, formula, found, tolerance=1.0, whole=None):
    off = 100.0 * (found - formula) / (whole or formula)
    print("| %s | %.5g | %.5g | %+.2f %% |" % (name, formula, found, off), flush=True)
    if not abs(off) <= tolerance:
        bad("%s: %.6g is not %.6g (%.2f %%)" % (name, found, formula, off))


class Block:
    """A box of 10-node tetrahedra (each little box cut into six)."""

    def __init__(self, size, cells, at=(0.0, 0.0, 0.0), first=1):
        places, self.points, self.tets = {}, [], []

        def node(p):
            if p not in places:
                places[p] = len(self.points)
                self.points.append([at[k] + size[k] * p[k] / (2.0 * cells[k]) for k in range(3)])
            return places[p]

        for cell in itertools.product(*(range(n) for n in cells)):
            for way in itertools.permutations(range(3)):
                corners = [tuple(2 * c for c in cell)]
                for k in way:
                    corners.append(tuple(c + (2 if j == k else 0) for j, c in enumerate(corners[-1])))
                if list(way) in ([0, 2, 1], [1, 0, 2], [2, 1, 0]):  # (the others are turned round)
                    corners[1], corners[2] = corners[2], corners[1]
                mids = [tuple((a + b) // 2 for a, b in zip(corners[i], corners[j])) for i, j in MIDDLES]
                self.tets.append([node(p) for p in corners + mids])
        self.points, self.tets = np.array(self.points), np.array(self.tets)
        self.first = first
        self.size = size
        self.least = event.least_height(self.points[self.tets[:, :4]])
        volume = size[0] * size[1] * size[2] / len(self.tets)
        self.share = np.zeros(len(self.points))  # of the volume, per node
        np.add.at(self.share, self.tets[:, :4].ravel(), -volume / 20)
        np.add.at(self.share, self.tets[:, 4:].ravel(), volume / 5)

    def ids(self, axis=None, at=0.0):
        rows = range(len(self.points))
        if axis is not None:
            rows = np.where(abs(self.points[:, axis] - at) < 1e-9)[0]
        return [self.first + int(i) for i in rows]

    def faces(self, axis, at):
        """[(element, face number)] of the faces in a plane."""
        there = abs(self.points[:, axis] - at) < 1e-9
        return [
            (self.first + e, k + 1)
            for e, tet in enumerate(self.tets)
            for k, face in enumerate(FACES)
            if there[tet[list(face)]].all()
        ]

    def loads(self, axis, at, pressure):
        return ["%d,P%d,%.13g" % (e, k, pressure) for e, k in self.faces(axis, at)]

    def cards(self, name, density=RHO):
        out = ["*NODE,NSET=N%s" % name]
        out += ["%d,%.13g,%.13g,%.13g" % ((self.first + i,) + tuple(p)) for i, p in enumerate(self.points)]
        out += ["*ELEMENT,TYPE=C3D10,ELSET=E%s" % name]
        out += [
            ",".join(str(n) for n in [self.first + e] + [self.first + int(i) for i in tet])
            for e, tet in enumerate(self.tets)
        ]
        out += ["*MATERIAL,NAME=M%s" % name, "*ELASTIC", "%.13g,0" % E, "*DENSITY", "%.13g" % (density * 1e-12)]
        return out + ["*SOLID SECTION,ELSET=E%s,MATERIAL=M%s" % (name, name)]


def follow(folder, blocks, model, inner, duration, moments, way, contact=False, calm=False, spin=0.0):
    """Solve; {"fields": {name: [(time, values)]}, "energies", "forces": [(time, f)], "plan"}."""
    parts = [(max(b.size), C, b.least, C) for b in blocks[:1]]
    elements, nodes = (sum(len(x) for x in y) for y in ([b.tets for b in blocks], [b.points for b in blocks]))
    made = event.plan(duration, moments, parts, elements, nodes, contact, calm=calm, spin=spin, way=way)
    times = [duration * (k + 1) / moments for k in range(moments)]
    lines = list(model)
    made = event.rounded(made, moments)
    results = "FREQUENCY=%d" % max(1, made["steps"] // moments)
    if way == event.IMPLICIT and not made["even"]:
        results = "TIME POINTS=WHEN"
        lines += ["*TIME POINTS,NAME=WHEN"] + ["%.13g" % t for t in times]
    lines += ["*ELSET,ELSET=ALL", "EA"]
    said = "\n".join(line.replace("WHEN_WRITTEN", results) for line in inner)
    said += "\n*EL PRINT,ELSET=ALL,%s,TOTALS=ONLY\nELSE,ELKE\n" % results
    text = "\n".join(lines) + "\n" + event.dynamic_step(made, duration, said, results, False, contact)
    path = os.path.join(folder, "deck")
    with open(path + ".inp", "w", encoding="ascii") as handle:
        handle.write(text)
    run = subprocess.run(
        [program(), "-i", "deck"], cwd=folder, capture_output=True, text=True, errors="replace", timeout=600
    )
    if "Job finished" not in run.stdout or "*ERROR" in run.stdout:
        raise RuntimeError("CalculiX: %s" % run.stdout[-1500:])
    stamps, fields = [], {}
    # (the times are known when all of the file is read)
    found = sio.read_fields(path + ".frd", ("DISP", "VELO"), None, stamps)
    for (name, _step, ids, values), at in zip(found, stamps):
        order = np.argsort(np.asarray(ids))
        fields.setdefault(name, []).append((at, np.asarray(values)[order, :3]))
    return {
        "fields": fields,
        "energies": event.energies(run.stdout),
        "forces": totals(path + ".dat"),
        "plan": made,
    }


def program():
    found = os.environ.get("FISSION180_CCX")
    if found:
        return found
    from fission180 import simulation

    return simulation._binary("ccx")


def totals(path):
    """[(time, (fx, fy, fz))] of the forces printed as a total."""
    out, time = [], None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            words = line.split()
            if "force" in line and "time" in words:
                time = float(words[-1])
            elif time is not None and len(words) == 3:
                out.append((time, tuple(float(w) for w in words)))
                time = None
    return out


def middle(block, values):
    """The mean over the block's volume."""
    rows = values[block.first - 1 : block.first - 1 + len(block.points)]
    return (block.share[:, None] * rows).sum(axis=0) / block.share.sum()


def lets_go(rows, level):
    """When [(time, force)] falls under a level for good (between two moments: on the straight line)."""
    k = max(i for i, (_t, f) in enumerate(rows) if f > level)
    (a, fa), (b, fb) = rows[k], rows[k + 1]
    return a + (b - a) * (fa - level) / (fa - fb)


def lost(name, done, tolerance):
    share, at = event.losing(done["energies"])
    check("%s: energy lost, %%" % name, 0.0, 100 * share, tolerance, whole=100)


@case
def fall(folder):
    """A block thrown up under gravity: v t - g t2 / 2."""
    block = Block((20.0, 20.0, 20.0), (2, 2, 2))
    g, up, end = 9806.65, 980.665, 0.2
    model = block.cards("A") + event.speed_cards({n: (0.0, 0.0, up) for n in block.ids()})
    inner = ["*DLOAD", "EA,GRAV,%.13g,0,0,-1" % g]
    done = follow(folder, [block], model, inner, end, 4, event.IMPLICIT, calm=True)
    check("Thrown up: height of the top, mm", up**2 / 2 / g, middle(block, done["fields"]["DISP"][1][1])[2], 0.1)
    check("Thrown up: speed when it is back, mm/s", -up, middle(block, done["fields"]["VELO"][3][1])[2], 0.1)
    lost("Thrown up", done, 0.1)


@case
def spin(folder):
    """A free block that turns: by speed x time (0.1 rad per step lose no more than 1 % of the energy)."""
    block = Block((20.0, 10.0, 10.0), (2, 1, 1))
    speed, end = 1000.0, 2e-3
    points = {block.first + i: tuple(p) for i, p in enumerate(block.points)}
    start = event.start_speeds([("angular", (speed, (0, 0, 1), (10.0, 5.0, 5.0)), block.ids())], points)
    model = block.cards("A") + event.speed_cards(start)
    done = follow(folder, [block], model, [], end, 4, event.IMPLICIT, calm=True, spin=speed)
    after = block.points + done["fields"]["DISP"][-1][1]
    a = int(np.argmin(np.linalg.norm(block.points - [0, 5, 5], axis=1)))
    b = int(np.argmin(np.linalg.norm(block.points - [20, 5, 5], axis=1)))
    way = after[b] - after[a]
    check("Turning block: angle, rad", speed * end, math.atan2(way[1], way[0]), 1.0)
    lost("Turning block", done, 1.5)


def _touching(bar, wall):
    """The bar's low end meets the wall's top (its faces, never just its nodes: the solver would not know
    their area)."""
    out = ["*SURFACE,NAME=LOW,TYPE=ELEMENT"] + ["%d,S%d" % row for row in bar.faces(2, 0.0)]
    out += ["*SURFACE,NAME=TOP,TYPE=ELEMENT"] + ["%d,S%d" % row for row in wall.faces(2, 0.0)]
    out += ["*SURFACE INTERACTION,NAME=TOUCH", "*SURFACE BEHAVIOR,PRESSURE-OVERCLOSURE=LINEAR"]
    out += ["%.13g,0.001" % (5 * E / 5.0)]
    return out + ["*CONTACT PAIR,INTERACTION=TOUCH,TYPE=NODE TO SURFACE", "LOW,TOP"]


def _cube(folder, way):
    """A steel cube that fell 500 mm: free again after the hit, nothing may take its energy. The solver's own
    sum of the explicit way swings by 7 % there; with the mass in the nodes it has to stay."""
    speed, length = 3131.6, 10.0
    cube = Block((length,) * 3, (3, 3, 3))
    wall = Block((20.0, 20.0, 5.0), (2, 2, 1), (-5.0, -5.0, -5.0), first=len(cube.points) + 1)
    model = cube.cards("A") + wall.cards("B") + _touching(cube, wall)
    model = [line.replace("%.13g,0" % E, "%.13g,0.3" % E) if line == "%.13g,0" % E else line for line in model]
    model += ["*BOUNDARY", "NB,1,3"] + event.speed_cards({n: (0.0, 0.0, -speed) for n in cube.ids()})
    inner = ["*NODE PRINT,NSET=NB,WHEN_WRITTEN,TOTALS=ONLY", "RF"]
    done = follow(folder, [cube, wall], model, inner, 6 * event.crossing(length, C), 60, way, contact=True)
    rows = done["energies"]
    print("  (the solver's own sum, %s: %+.2f %%)" % (way, 100 * event.losing(rows)[0]))
    if way == event.EXPLICIT:
        mass = event.node_masses(cube.points, cube.tets, RHO * 1e-12)
        size = len(cube.points)
        known = [(t, float(0.5 * mass @ (v[:size] ** 2).sum(axis=1))) for t, v in done["fields"]["VELO"]]
        rows = event.lumped(rows, known, 0.5 * mass.sum() * speed**2, 1e-8)
    off = event.drift(rows)
    check("Cube, %s: energy lost after the hit, %%" % way, 0.0, 100 * off[-1], 2, whole=100)
    late = [100 * v for r, v in zip(rows, off) if r["contact"] == 0 and r["seconds"] > 6e-6]
    check("Cube, %s: how much it swings when free, %%" % way, 0.0, max(late) - min(late), 1, whole=100)
    print("  (%d moments)" % len(late))


def _wall(folder, way):
    length, speed = 100.0, 5000.0
    bar = Block((10.0, 10.0, length), (2, 2, 20))
    wall = Block((20.0, 20.0, 5.0), (2, 2, 1), (-5.0, -5.0, -5.0), first=len(bar.points) + 1)
    model = bar.cards("A") + wall.cards("B")
    model += _touching(bar, wall)
    model += ["*BOUNDARY", "NB,1,3"] + event.speed_cards({n: (0.0, 0.0, -speed) for n in bar.ids()})
    there = event.crossing(length, C)
    inner = ["*NODE PRINT,NSET=NB,WHEN_WRITTEN,TOTALS=ONLY", "RF"]
    done = follow(folder, [bar, wall], model, inner, 1.4 * there, 70, way, contact=True)
    name, full = "Bar at a wall, %s" % way, RHO * 1e-12 * C * speed
    level = [abs(f[2]) / 100.0 for t, f in done["forces"] if 0.2 * there < t < 0.8 * there]
    check("%s: pressure rho c v, MPa" % name, full, sum(level) / len(level), 1.5)
    off = lets_go([(t, abs(f[2])) for t, f in done["forces"]], 50.0 * full)
    check("%s: contact time 2 L / c, us" % name, there * 1e6, off * 1e6, 4)
    check("%s: speed away, mm/s" % name, speed, middle(bar, done["fields"]["VELO"][-1][1])[2], 4)
    lost(name, done, 3)


@case
def wall(folder):
    """A bar flies at a rigid wall (one-dimensional waves)."""
    _wall(folder, event.IMPLICIT)


@case
def cube(folder):
    _cube(folder, event.EXPLICIT)


@slow
def cube_implicit(folder):
    _cube(folder, event.IMPLICIT)


@slow
def wall_explicit(folder):
    _wall(folder, event.EXPLICIT)


def _sudden(folder, way):
    length, pressure = 100.0, 100.0
    bar = Block((length, 10.0, 10.0), (12, 1, 1))
    there = event.crossing(length, C)
    model = bar.cards("A") + ["*NSET,NSET=END"] + ["%d," % n for n in bar.ids(0, 0.0)]
    model += ["*BOUNDARY", "END,1,3"]
    inner = ["*DLOAD"] + bar.loads(0, length, -pressure)
    inner += ["*NODE PRINT,NSET=END,WHEN_WRITTEN,TOTALS=ONLY", "RF"]
    done = follow(folder, [bar], model, inner, 2 * there, 40, way)
    end = [n - 1 for n in bar.ids(0, length)]
    most = max(rows[end, 0].mean() for _t, rows in done["fields"]["DISP"])
    check("Load at once, %s: largest stretch, mm" % way, 2 * pressure * length / E, most, 3)
    lost("Load at once, %s" % way, done, 3)


@case
def sudden(folder):
    """A load that is there at once: twice the stretch of a slow one."""
    _sudden(folder, event.IMPLICIT)


@slow
def sudden_explicit(folder):
    _sudden(folder, event.EXPLICIT)


def _driven(folder, way, more=()):
    """The bar again, its far end driven on at the same speed: rho c v on the wall until the wave has been
    there and back, then three times as much (it comes back doubled from the driven end)."""
    length, speed = 100.0, 5000.0
    bar = Block((10.0, 10.0, length), (2, 2, 20))
    wall = Block((20.0, 20.0, 5.0), (2, 2, 1), (-5.0, -5.0, -5.0), first=len(bar.points) + 1)
    there = event.crossing(length, C)
    end = 1.8 * there
    model = bar.cards("A") + wall.cards("B") + _touching(bar, wall)
    model += ["*NSET,NSET=END"] + ["%d," % n for n in bar.ids(2, length)]
    model += ["*BOUNDARY", "NB,1,3"] + event.speed_cards({n: (0.0, 0.0, -speed) for n in bar.ids()})
    model += ["*AMPLITUDE,NAME=GO", "0,0,%.13g,1" % end] + list(more)
    inner = ["*BOUNDARY,AMPLITUDE=GO", "END,3,3,%.13g" % (-speed * end)]
    inner += ["*NODE PRINT,NSET=NB,WHEN_WRITTEN,TOTALS=ONLY", "RF"]
    done = follow(folder, [bar, wall], model, inner, end, 90, way, contact=True)
    full = RHO * 1e-12 * C * speed
    for name, a, b, times in (("first", 0.2, 0.8, 1), ("then", 1.2, 1.7, 3)):
        level = [abs(f[2]) / 100.0 for t, f in done["forces"] if a * there < t < b * there]
        check("Bar driven at a wall, %s: %s, MPa" % (way, name), times * full, sum(level) / len(level), 3)
    return done


@slow
def driven_explicit(folder):
    _driven(folder, event.EXPLICIT)


def main():
    only = os.environ.get("EVENT_SOLVER_ONLY", "").split()
    run = CASES + (MORE if only or os.environ.get("EVENT_SOLVER_MORE") else [])
    count = 0
    for function in run:
        if only and function.__name__ not in only:
            continue
        folder = tempfile.mkdtemp(prefix="fission180_event_solver_")
        try:
            function(folder)
            count += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        finally:
            shutil.rmtree(folder, ignore_errors=True)
    print("\nevent solver done %d" % count, flush=True)


if __name__ == "__main__":
    main()
