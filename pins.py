# SPDX-License-Identifier: LGPL-2.1-or-later
"""Openings through finished solids that are narrower than half a cube of the study: nobody asked for them, no printer makes them,
and no form can have them.

    SCRIPT=pins.py run.sh <checkout> <folder with <name>.brep, as judge.py leaves them> [name ...]

For each body the Euler number (2, less 2 for each opening through it) as it is, and with everything narrower than 0.6 and 1.2 mm
shut, in cubes of 0.3 mm. Three times the same number: no pinholes."""
import argparse, os, sys

a = argparse.ArgumentParser()
a.add_argument("--tree", required=True); a.add_argument("--out", required=True); a.add_argument("names", nargs="*")
a = a.parse_args()
sys.path.insert(0, os.path.join(a.tree, "src", "Mod", "Fission180"))
import FreeCAD, Part, numpy as np  # noqa: E402,F401
from scipy import ndimage  # noqa: E402
from fission180 import voxel_body_core as core, voxel_core, voxelize_core  # noqa: E402

E, many = 0.3, 0
for name in a.names or sorted(f[:-5] for f in os.listdir(a.out) if f.endswith(".brep")):
    s = Part.Shape(); s.importBrep(os.path.join(a.out, name + ".brep"))
    p, t = s.Solids[0].tessellate(0.02)
    p, t = core._whole([tuple(q) for q in p], t)
    low = p.min(axis=0) - 2.31 * E
    there = voxelize_core.fill(voxel_core.Grid(low, E, np.ceil((p.max(axis=0) - low) / E).astype(int) + 3), p, t) >= 0.5
    far, said = ndimage.distance_transform_edt(~there) * E, [2 * core._euler(there)]
    for wide in (0.6, 1.2):
        said.append(2 * core._euler(ndimage.distance_transform_edt(far <= wide / 2) * E > wide / 2))
    many += len(set(said)) > 1
    print("%-14s exact %d, cubes %d, under 0.6 mm shut %d, under 1.2 mm shut %d%s" % (
        name, len(np.unique(t)) - len(t) // 2, *said, "   PINHOLES" if len(set(said)) > 1 else ""), flush=True)
print("PINS in %d" % many)
