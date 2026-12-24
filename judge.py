# SPDX-License-Identifier: LGPL-2.1-or-later
"""The set of real optimizer results that a body must come out of well: seven criteria for each solid.

    judge.py --tree <checkout> --out <folder> [-j 3] [name ...]      (with FreeCAD's own python; it needs VTK and Gmsh)

Runs each body of bodies/ in a process of its own through voxel_solid.solid of that checkout and writes <out>/<name>.brep and
.json; bodies already in <out> are left alone, so it can be started again. Prints a table and "SET ok 24 of 24".
1 valid: one closed valid solid         2 clean: voxel_solid.flaw finds nothing (crossings, tiny edges, slivers, strips)
3 gmsh: meshes at 6 and 3 mm            4 quality: the worst tetrahedron is not below 0.001 (0: flat, 1: even)
5 volume: within 1 % of what was asked  6 thin: nowhere more than half a cube thinner than the density is at that place
7 ribs: no rib of the density missing, no opening of it closed
Written on its own, not with the code it judges: 6 (rays) uses none of its measures. 2 and 7 are that code's own checks."""
import argparse, json, os, pickle, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = ("valid", "clean", "gmsh", "quality", "volume", "thin", "ribs")


def rays(p, t, vtk, np):
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    points, cells, data = vtk.vtkPoints(), vtk.vtkCellArray(), vtk.vtkPolyData()
    points.SetData(numpy_to_vtk(np.asarray(p, float), deep=1))
    cells.SetCells(len(t), numpy_to_vtkIdTypeArray(np.column_stack([np.full(len(t), 3), t]).astype(np.int64).ravel(), deep=1))
    data.SetPoints(points); data.SetPolys(cells)
    lines = vtk.vtkStaticCellLocator(); lines.SetDataSet(data); lines.BuildLocator()
    c = np.asarray(p, float)[t]
    n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]); area = np.linalg.norm(n, axis=1)
    n = n / np.maximum(area, 1e-300)[:, None]
    far, pc, part, at, cell = [0.0] * 3, [0.0] * 3, vtk.mutable(0.0), vtk.mutable(0), vtk.mutable(0)

    def hit(a, b):
        """(how far from a, which triangle) of the first one between a and b."""
        if not lines.IntersectWithLine(a, b, 1e-9, part, far, pc, at, cell):
            return None
        return float(np.linalg.norm(np.array(far) - a)), int(cell)
    return hit, c.mean(axis=1), area / 2, n, data


def thinner(solid, density, known, origin, h, shape, vs, np):
    """(ok, words): how thick the solid is, seen from each of its facets, against the density along the same line."""
    import vtk
    from scipy import ndimage
    from fission180 import lattice_core, mesh_boolean_core
    p, t = solid.tessellate(0.02 * h)
    hit, middle, area, n, _keep = rays([tuple(q) for q in p], np.array(t), vtk, np)
    thick = np.full(len(middle), 99.0)
    for k in range(len(middle)):
        got = hit(middle[k] - 1e-4 * n[k], middle[k] - 6 * h * n[k])
        if got and n[got[1]] @ n[k] < -0.9:
            thick[k] = got[0]
    near = ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True)
    rho = np.where(known, density, 0.0)[tuple(near)]  # (beyond what is known: as the nearest)
    f = np.pad(np.pad(rho, 2, mode="edge") - 0.5, 1, constant_values=-0.5)
    march = lattice_core.Marcher(f.shape[0], f.shape[1])
    for q in range(f.shape[2]):
        march.layer(f[:, :, q].T.astype(np.float32))
    q, u = march.result()
    a, b = vs.mesh_of(shape, h)
    q, u = mesh_boolean_core.boolean(origin + h * (q - 2.5), u, np.array(a), np.array(b), "Intersect")
    own, _m, _a, un, _keep2 = rays(q, np.asarray(u), vtk, np)

    def leave(o, w):  # how far it is to the density's wall from inside it; 0: not in it
        got = own(o, o + w * 50 * h)
        return got[0] if got and un[got[1]] @ w > 0 else 0.0
    here = np.flatnonzero((thick < 2 * h) & (area > 1e-5 * h * h))
    there, less = np.zeros(len(middle)), np.zeros(len(middle))
    for i in here:
        w = -n[i]
        e1 = np.cross(w, [1, 0, 0] if abs(w[0]) < 0.6 else [0, 1, 0]); e1 /= np.linalg.norm(e1)
        e2, o, best = np.cross(w, e1), middle[i] + 0.5 * thick[i] * w, 1e9
        for x, y in [(x, y) for x in (0, -0.7, 0.7) for y in (0, -0.7, 0.7)]:  # (the least of nine lines side by side)
            g = o + h * (x * e1 + y * e2)
            one, two = leave(g, w), leave(g, -w)
            best = min(best, one + two if one and two else 0.0)
        there[i], less[i] = best, best - thick[i]
    if not len(here):
        return True, "nothing under two cubes"
    bad = float(area[less > 0.5 * h].sum())
    i, j = here[np.argmin(thick[here])], int(np.argmax(less))
    return bad <= 0.05 * h * h, "thinnest %.2f mm at (%.1f, %.1f, %.1f), density there %.2f; most lost %.2f mm at (%.1f, %.1f, %.1f), limit %.2f, on %.2f mm2" % (
        (thick[i],) + tuple(middle[i]) + (there[i], less[j]) + tuple(middle[j]) + (0.5 * h, bad))


def one(tree, out, name):
    module = os.path.join(tree, "src", "Mod", "Fission180")
    sys.path.insert(0, module)
    import FreeCAD, Part, numpy as np  # noqa: F401
    from fission180 import voxel_core, voxel_solid as vs
    from Fission180Tests.headless.voxel_body_check import tetrahedra
    folder, row = os.path.join(HERE, "bodies", name), {}

    def read(path):
        s = Part.Shape(); s.importBrep(path)
        return s.Solids[0] if s.Solids else s.Faces[0]
    z = np.load(os.path.join(folder, "in.npz"))
    grid, h, known = voxel_core.Grid(z["origin"], float(z["step"]), z["density"].shape), float(z["step"]), z["known"].astype(bool)
    shape = read(os.path.join(folder, "shape.brep"))
    keep = [read(os.path.join(folder, f)) for f in sorted(os.listdir(folder)) if f.startswith("keep")]
    more, rule = {}, os.path.join(folder, "rule.pkl")
    if os.path.exists(rule):
        with open(rule, "rb") as f:
            more["rule"] = pickle.load(f)
    begun = time.time()
    try:
        made = vs.solid(grid, z["density"], shape, keep=keep, volume=float(z["volume"]) or None, known=known, **more)
        s, f = made.shape, made.facts
        row.update(seconds=round(time.time() - begun, 1), faces=len(s.Faces), tries=f["tries"], mended=f.get("mended"), dropped=f["dropped"])
        s.exportBrep(os.path.join(out, name + ".brep"))
        flaw, off = vs.flaw(s, h), 100 * (s.Volume / f["asked"] - 1)
        worst = []
        for size in (6.0, 3.0):
            many, _volume, quality, said = tetrahedra(s, size)
            worst.append(float(quality.min()) if many else -1.0)
        p, t = s.tessellate(0.02 * h)
        ribs, webs = made.work.against_density(*vs.core._whole([tuple(q) for q in p], t)) if hasattr(made.work, "against_density") else ([], [])
        ok, words = thinner(s, z["density"], known, z["origin"], h, shape, vs, np)
        row["is"] = {"valid": bool(s.isValid() and len(s.Solids) == 1 and s.isClosed()), "clean": not flaw, "gmsh": min(worst) >= 0,
                     "quality": min(worst) >= 1e-3, "volume": abs(off) <= 1.0, "thin": bool(ok), "ribs": not ribs and not webs}
        row["says"] = "quality %.4f %.4f, volume %+.2f %%, %s, ribs lost %d, webs %d %s" % (worst[0], worst[1], off, words, len(ribs), len(webs), flaw or "")
    except Exception as exc:
        row.update(seconds=round(time.time() - begun, 1), says=repr(exc)[:400])
        row["is"] = {}
        row["refused"] = isinstance(exc, voxel_core.VoxelError)
    with open(os.path.join(out, name + ".json"), "w") as f:
        json.dump(row, f, indent=1)
    sys.stdout.flush()
    os._exit(0)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--tree", required=True); a.add_argument("--out", required=True); a.add_argument("--one")
    a.add_argument("-j", type=int, default=3); a.add_argument("names", nargs="*")
    a = a.parse_args()
    a.tree, a.out = os.path.abspath(a.tree), os.path.abspath(a.out)
    os.makedirs(a.out, exist_ok=True)
    if a.one:
        return one(a.tree, a.out, a.one)
    names, running = a.names or sorted(os.listdir(os.path.join(HERE, "bodies"))), []
    todo = [n for n in names if not os.path.exists(os.path.join(a.out, n + ".json"))]
    while todo or running:
        while todo and len(running) < a.j:
            n = todo.pop(0)
            with open(os.path.join(a.out, n + ".log"), "w") as log:
                running.append((n, time.time(), subprocess.Popen([sys.executable, os.path.abspath(__file__), "--tree", a.tree, "--out", a.out, "--one", n], stdout=log, stderr=log)))
        for r in list(running):
            if r[2].poll() is not None or time.time() - r[1] > 900:
                r[2].kill(); running.remove(r)
                print("done", r[0], "%.0f s" % (time.time() - r[1]), flush=True)
        time.sleep(0.5)
    good = 0
    for n in names:
        path = os.path.join(a.out, n + ".json")
        row = json.load(open(path)) if os.path.exists(path) else {"is": {}, "says": "no result: it crashed or took over 900 s, see the .log"}
        fine = bool(row["is"]) and all(row["is"].values()); good += fine
        bad = "ok" if fine else ("REFUSED" if row.get("refused") else "FAIL " + " ".join(k for k in NAMES if not row["is"].get(k)))
        print("%-13s %-22s %5.0f s  tries %s mended %s dropped %.1f  %s" % (n, bad, row.get("seconds") or 0, row.get("tries"), row.get("mended"), row.get("dropped") or 0, row["says"]))
    print("SET ok %d of %d" % (good, len(names)), flush=True)


main()
