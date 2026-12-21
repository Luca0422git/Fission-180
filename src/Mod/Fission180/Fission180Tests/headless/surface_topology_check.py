# SPDX-License-Identifier: LGPL-2.1-or-later
"""The surface bookkeeping that files edges and faces by hash code (efficiency wave: S14-03
free_edges and shells_or_faces, S14-04 Trim's cells) gives the same answers as the code before
it, kept below (OLD_*). Real FreeCAD, no window; run by
Fission180Tests/unit/test_surface_topology_freecad.py. Open shells (a plate with pockets, its top
taken away; random faces taken out of solids), loose faces, a seam, a closed shell; Trim cells of
open shells cut by planes and by a cylinder. Prints "topology check BAD <what>" for every
difference, "topology check done <n>" at the end, and "topology check time ..." for the record."""

import random

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from fission180 import surface_geom as g

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("topology check %s %s" % ("ok" if ok else "BAD", what), flush=True)


# -- the code before the change (surface_geom.py at 84fcd3ad7e) -----------------------------------
def OLD_free_edges(shape):
    found = []
    if shape is None or shape.isNull():
        return found
    in_shell = []
    for shell in shape.Shells:
        in_shell.extend(shell.Faces)
        try:
            found.extend(shell.getFreeEdges().Edges)
        except Exception:
            pass
    for face in shape.Faces:
        if any(face.isSame(f) for f in in_shell):
            continue
        try:
            found.extend(Part.Shell([face]).getFreeEdges().Edges)
        except Exception:
            pass
    own = []
    for edge in found:
        match = next((e for e in shape.Edges if e.isSame(edge)), None)
        if match is None:
            match = g._same_place_edge(shape.Edges, edge)
        if match is not None and not any(match.isSame(o) for o in own):
            own.append(match)
    return own


def OLD_shells_or_faces(shape):
    pieces = list(shape.Shells)
    taken = [f for s in pieces for f in s.Faces]
    for face in shape.Faces:
        if not any(face.isSame(t) for t in taken):
            pieces.append(face)
    return pieces


def OLD_cells_for_trim(target, cutter):
    faces = list(target.Faces)
    if not faces:
        return []
    args = list(faces) + [cutter]
    try:
        _result, pieces_map = args[0].generalFuse(args[1:])
    except Exception as exc:
        raise g.SurfaceError("The trim tool cannot cut this surface (%s)." % exc)
    pieces = []
    for i, face in enumerate(faces):
        found = [f for shape in (pieces_map[i] if i < len(pieces_map) else []) for f in shape.Faces]
        pieces.extend(found or [face])
    parent = list(range(len(pieces)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(pieces)):
        for j in range(i + 1, len(pieces)):
            if find(i) == find(j):
                continue
            for e1 in pieces[i].Edges:
                if any(e1.isSame(e2) for e2 in pieces[j].Edges) and not g._on(cutter, e1):
                    parent[find(i)] = find(j)
                    break
    groups = {}
    for i, face in enumerate(pieces):
        groups.setdefault(find(i), []).append(face)
    cells = []
    for members in groups.values():
        biggest = max(members, key=lambda f: f.Area)
        cells.append(
            {"faces": members, "point": g.face_point(biggest), "size": sum(f.Area for f in members)}
        )
    cells.sort(key=lambda c: (-round(c["size"], 6), tuple(round(x, 6) for x in c["point"])))
    return cells


# -- shapes --------------------------------------------------------------------------------------
def plate(nx, ny):
    big = Part.makeBox(20 + nx * 23, 20 + ny * 22, 20)
    cuts = [
        Part.makeBox(8, 8, 10, V(10 + ix * 23, 10 + iy * 22, 10))
        for ix in range(nx)
        for iy in range(ny)
    ]
    return big.cut(Part.makeCompound(cuts)) if cuts else big


def open_plate(nx, ny):
    """The plate without its top face: an open shell with pockets."""
    s = plate(nx, ny)
    top = max(s.Faces, key=lambda f: f.CenterOfMass.z if abs(f.normalAt(0, 0).z) > 0.99 else -1e9)
    return Part.Shell([f for f in s.Faces if not f.isSame(top)])


def surfaces(rng):
    """Open shells, loose faces and mixtures, with their names."""
    found = [("open plate 2x2", open_plate(2, 2)), ("open plate 4x3", open_plate(4, 3))]
    solids = [
        plate(2, 1),
        Part.makeCylinder(5, 10),
        Part.makeSphere(6),
        Part.makeBox(10, 10, 10).fuse(Part.makeCylinder(3, 15, V(5, 5, 0))).removeSplitter(),
        Part.makeCone(4, 1, 6).fuse(Part.makeBox(8, 8, 2, V(-4, -4, -2))),
    ]
    for n, solid in enumerate(solids):
        faces = solid.Faces
        for k in range(3):
            keep = [f for f in faces if rng.random() < 0.7] or faces[:1]
            try:
                shell = Part.Shell(keep)
            except Exception:
                shell = Part.makeCompound(keep)
            found.append(("solid %d, faces taken out (%d)" % (n, k), shell))
            loose = Part.makeCompound([f.copy() for f in keep[:3]])
            found.append(("solid %d, loose copies (%d)" % (n, k), loose))
            mixed = Part.makeCompound([shell] + [f.copy() for f in faces[-2:]])
            found.append(("solid %d, a shell and loose faces (%d)" % (n, k), mixed))
    found.append(("a closed shell", Part.makeBox(5, 5, 5).Shells[0]))
    found.append(("one face", Part.makePlane(10, 10)))
    found.append(("a cylinder side with its seam", Part.makeCylinder(4, 8).Faces[0]))
    return found


def _same_list(a, b):
    return len(a) == len(b) and all(x.isSame(y) for x, y in zip(a, b))


def _same_cells(a, b):
    """Two cell lists alike. Each Trim cuts the surface anew (generalFuse makes new faces),
    so the faces are compared by where they are: area and centre."""

    def look(face):
        c = face.CenterOfMass
        return (round(face.Area, 9), round(c.x, 9), round(c.y, 9), round(c.z, 9))

    return len(a) == len(b) and all(
        [look(f) for f in x["faces"]] == [look(f) for f in y["faces"]]
        and abs(x["size"] - y["size"]) < 1e-9
        and all(abs(p - q) < 1e-9 for p, q in zip(x["point"], y["point"]))
        for x, y in zip(a, b)
    )


def _ms(fn, runs=3):
    best = None
    for _ in range(runs):
        start = work_clock.start()
        fn()
        took = work_clock.since(start) * 1000.0
        best = took if best is None else min(best, took)
    return best


def check_free_edges_and_pieces():
    rng = random.Random(4)
    differ = []
    for name, shape in surfaces(rng):
        if not _same_list(OLD_free_edges(shape), g.free_edges(shape)):
            differ.append("free edges: " + name)
        if not _same_list(OLD_shells_or_faces(shape), g.shells_or_faces(shape)):
            differ.append("pieces: " + name)
    _print(
        not differ,
        "free edges and pieces of %d surfaces%s"
        % (len(surfaces(rng)), (": " + "; ".join(differ)) if differ else ""),
    )
    _print(g.free_edges(None) == [] and g.free_edges(Part.Shape()) == [], "no shape, no edges")


def check_cells():
    differ = []
    tried = 0
    shells = [open_plate(2, 2), open_plate(3, 1)]
    cutters = []
    for shell in shells:
        box = shell.BoundBox
        cutters.append(Part.makePlane(400, 400, V(box.Center.x, -100, -100), V(1, 0, 0)))
        cutters.append(Part.makePlane(400, 400, V(-100, box.Center.y + 3, -100), V(0, 1, 0)))
        cutters.append(Part.makePlane(400, 400, V(-100, -100, 15), V(0, 0, 1)))
        cutters.append(Part.makeCylinder(12, 60, V(box.Center.x, box.Center.y, -20)).Faces[0])
    for shell in shells:
        for cutter in cutters:
            try:
                old = OLD_cells_for_trim(shell, cutter)
            except g.SurfaceError:
                continue
            new = g.cells_for_trim(shell, cutter)
            tried += 1
            if not _same_cells(old, new):
                differ.append(tried)
            if tried == 1:
                _print(len(new) > 1, "a cut gave several cells (%d)" % len(new))
    _print(tried >= 6 and not differ, "trim cells of %d cuts: %d differ" % (tried, len(differ)))


def time_them():
    shell = open_plate(8, 5)
    faces = shell.countElement("Face")
    print(
        "topology check time free edges %d faces old %.0f new %.0f"
        % (faces, _ms(lambda: OLD_free_edges(shell), 1), _ms(lambda: g.free_edges(shell), 3)),
        flush=True,
    )
    _print(_same_list(OLD_free_edges(shell), g.free_edges(shell)), "free edges at %d faces" % faces)
    pieces = Part.makeCompound([shell] + [f.copy() for f in shell.Faces[:40]])
    print(
        "topology check time pieces %d faces old %.0f new %.0f"
        % (
            pieces.countElement("Face"),
            _ms(lambda: OLD_shells_or_faces(pieces)),
            _ms(lambda: g.shells_or_faces(pieces)),
        ),
        flush=True,
    )
    cutter = Part.makePlane(400, 400, V((20 + 8 * 23) / 2.0, -100, -100), V(1, 0, 0))
    old = []
    new = []
    took_old = _ms(lambda: old.append(OLD_cells_for_trim(shell, cutter)), 1)
    took_new = _ms(lambda: new.append(g.cells_for_trim(shell, cutter)), 1)
    print(
        "topology check time trim cells %d faces old %.0f new %.0f" % (faces, took_old, took_new),
        flush=True,
    )
    _print(
        _same_cells(old[0], new[-1]), "trim cells at %d faces (%d cells)" % (faces, len(new[-1]))
    )


def main(timing=False):
    """timing: also the 205-face plate, old and new timed (the old code takes ~15 s there)."""
    for check in (check_free_edges_and_pieces, check_cells) + ((time_them,) if timing else ()):
        try:
            check()
        except Exception as exc:
            _print(False, "%s raised %s" % (check.__name__, exc))
    print("topology check done %d" % _count[0], flush=True)
