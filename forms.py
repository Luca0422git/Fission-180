# SPDX-License-Identifier: LGPL-2.1-or-later
"""How many of the set's bodies become a form that can be edited, and what is wrong with the ones that do.

    SCRIPT=forms.py run.sh <checkout> <out folder> [-j 3] [name ...]

Each body: voxel_solid.solid, then voxel_solid.form. A refusal in words is honest and counted on its own; a form that comes out has
to be right: 1 one valid solid; 2 meshes at 9, 6 and 3 mm with no element under 0.001, tried as in judge.py; 3 volume within 2 % of
the solid's; 4 as many holes through it as the solid; 5 no point of the solid's surface farther than a cube from the form's, and none
of the form's farther than a cube from the solid's (points at most half a cube apart). "cage" is which one it came out on, "cuts" how
many got as far as being cut to the part."""
import argparse, json, os, pickle, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from judge import meshed  # noqa: E402

NAMES, LONGEST = ("valid", "mesh", "volume", "holes", "near"), 1200


def one(tree, out, name):
    sys.path.insert(0, os.path.join(tree, "src", "Mod", "Fission180"))
    import FreeCAD, Part, numpy as np  # noqa: F401
    from fission180 import mesh_boolean_core, mesh_distance_core, simulation, voxel_core, voxel_solid as vs
    if not hasattr(mesh_boolean_core, "_grid_pairs"):  # (a checkout from before the faster search: else the step's two minutes run out)
        import new_search
        mesh_boolean_core._box_pairs = new_search._box_pairs
    folder, row = os.path.join(HERE, "bodies", name), {"is": {}}

    def read(path):
        s = Part.Shape(); s.importBrep(path)
        return s.Solids[0] if s.Solids else s.Faces[0]
    z = np.load(os.path.join(folder, "in.npz")); h = float(z["step"])
    keep = [read(os.path.join(folder, f)) for f in sorted(os.listdir(folder)) if f.startswith("keep")]
    more, rule = {}, os.path.join(folder, "rule.pkl")
    if os.path.exists(rule):
        with open(rule, "rb") as f:
            more["rule"] = pickle.load(f)

    def solid():
        return vs.solid(voxel_core.Grid(z["origin"], h, z["density"].shape), z["density"], read(os.path.join(folder, "shape.brep")),
                        keep=keep, volume=float(z["volume"]) or None, known=z["known"].astype(bool), **more)
    begun = time.time()
    try:
        made = solid()
        row["solid_seconds"] = round(time.time() - begun, 1); begun = time.time()
        got = vs.form(made)
        row["form_seconds"], s = round(time.time() - begun, 1), got.shape
        row["facts"] = {k: (round(float(v), 4) if isinstance(v, float) else v) for k, v in got.facts.items()}
        s.exportBrep(os.path.join(out, name + ".brep"))
        worst, again = [], ""
        for size in (9.0, 6.0, 3.0):
            found = 0.0
            for part, netgen in ((1.0, 1), (0.85, 1), (1.0, 0)):
                quality = meshed(s, part * size, simulation._binary("gmsh"), np, netgen)[0]
                found = max(found, float(quality.min()) if len(quality) else 0.0)
                if found >= 1e-3:
                    break
                again += " %g" % size
            worst.append(found)

        def of(shape):
            p, t = shape.tessellate(0.02 * h)
            p, t = vs.core._whole([tuple(q) for q in p], t)
            return np.asarray(p, dtype=float), np.asarray(t)

        def spread(c):  # points on triangles, at most about half a cube apart
            points = [c.reshape(-1, 3)]
            count = np.ceil(np.max([np.linalg.norm(c[:, i] - c[:, i - 1], axis=1) for i in range(3)], axis=0) / (0.5 * h)).astype(int)
            for n in np.unique(count[count > 1]):
                i, j = np.array([(i, j) for i in range(n + 1) for j in range(n + 1 - i)]).T / n
                points.append((c[count == n][:, None] * np.stack([i, j, 1 - i - j], axis=1)[None, :, :, None]).sum(axis=2).reshape(-1, 3))
            return np.vstack(points)

        def off(a, b):
            x = spread(a)
            return float(np.linalg.norm(mesh_distance_core.nearest(x, b, 20 * h) - x, axis=1).max())
        (p, t), (q, u) = of(s), of(made.shape)
        away, back = off(p[t], q[u]), off(q[u], p[t])
        change = 100 * (s.Volume / made.shape.Volume - 1)
        holes = [1 - vs._through(x) // 2 for x in (u, t)]
        row["is"] = {"valid": bool(s.isValid() and len(s.Solids) == 1 and s.isClosed()), "mesh": min(worst) >= 1e-3, "volume": abs(change) <= 2.0,
                     "holes": holes[0] == holes[1], "near": max(away, back) <= h}
        row["says"] = "worst element %.4f %.4f %.4f%s, volume %+.2f %%, holes %d and %d, off the solid %.2f mm, the solid off it %.2f mm (cube %.2f)" % (
            *worst, " again at" + again if again else "", change, *holes, away, back, h)
    except Exception as exc:
        row.update(says=repr(exc)[:300], refused=isinstance(exc, voxel_core.VoxelError) and "solid_seconds" in row)
        row["form_seconds" if "solid_seconds" in row else "solid_seconds"] = round(time.time() - begun, 1)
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
                running.append((n, time.time(), subprocess.Popen(
                    [sys.executable, os.path.abspath(__file__), "--tree", a.tree, "--out", a.out, "--one", n], stdout=log, stderr=log)))
        for r in list(running):
            if r[2].poll() is not None or time.time() - r[1] > LONGEST:
                r[2].kill(); running.remove(r)
                print("done", r[0], "%.0f s" % (time.time() - r[1]), flush=True)
        time.sleep(0.5)
    good = refused = 0
    for n in names:
        path = os.path.join(a.out, n + ".json")
        row = json.load(open(path)) if os.path.exists(path) else {"is": {}, "says": "no result: it crashed or took over %d s, see the .log" % LONGEST}
        fine, no, facts = bool(row["is"]) and all(row["is"].values()), bool(row.get("refused")), row.get("facts") or {}
        good += fine; refused += no
        bad = "ok" if fine else ("REFUSED" if no else "FAIL " + " ".join(k for k in NAMES if not row["is"].get(k)))
        print("%-13s %-20s solid %4.0f s, form %4.0f s, cage %s, cuts %s, %s faces  %s" % (
            n, bad, row.get("solid_seconds") or 0, row.get("form_seconds") or 0, facts.get("tries"), facts.get("cuts"), facts.get("faces"), row["says"]))
    print("FORMS right %d, refused %d, wrong %d of %d" % (good, refused, len(names) - good - refused, len(names)), flush=True)


if __name__ == "__main__":
    main()
