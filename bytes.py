# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whether the faster search for touching triangles (new_search.py) changes a body: each made twice by the same checkout, with its
own search and with the new one, and the two files held against one another byte for byte.

    SCRIPT=bytes.py run.sh <checkout with the OLD search> <out folder> [-j 3] [name ...]"""
import argparse, json, os, pickle, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LONGEST = 2400


def one(tree, out, name):
    sys.path.insert(0, os.path.join(tree, "src", "Mod", "Fission180"))
    import FreeCAD, Part, numpy as np  # noqa: F401
    import new_search
    from fission180 import mesh_boolean_core, voxel_core, voxel_solid as vs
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
    assert not hasattr(mesh_boolean_core, "_grid_pairs"), "this checkout has the new search already"
    said, own = {}, mesh_boolean_core._box_pairs
    for which, search in (("old", own), ("new", new_search._box_pairs)):
        mesh_boolean_core._box_pairs = search
        begun, path = time.time(), os.path.join(out, "%s_%s.brep" % (name, which))
        try:
            solid().shape.exportBrep(path)
            with open(path, "rb") as f:
                said[which] = f.read()
        except voxel_core.VoxelError as exc:
            said[which] = str(exc).encode()
        row[which] = round(time.time() - begun, 1)
    row["same"], row["bytes"] = said["old"] == said["new"], len(said["old"])
    if row["same"]:
        for which in said:
            if os.path.exists(os.path.join(out, "%s_%s.brep" % (name, which))):
                os.remove(os.path.join(out, "%s_%s.brep" % (name, which)))
    with open(os.path.join(out, name + ".json"), "w") as f:
        json.dump(row, f)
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
    same = 0
    for n in names:
        path = os.path.join(a.out, n + ".json")
        row = json.load(open(path)) if os.path.exists(path) else {}
        same += bool(row.get("same"))
        print("%-13s %-9s old %5s s  new %5s s  %s bytes" % (n, {True: "same", False: "DIFFERENT"}.get(row.get("same"), "NO RESULT"), row.get("old"), row.get("new"), row.get("bytes")))
    print("BYTES same %d of %d" % (same, len(names)), flush=True)


if __name__ == "__main__":
    main()
