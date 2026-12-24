# The bodies with creases, to look at on their own

From round 4 (1a299c96ead). Each loads without anything else; the study with its held faces, forces, load cases, material and the asked factor is in the FCStd.

| File | What |
|---|---|
| `crease-print-solid.FCStd` | print, outcome 1, 44.22 g, 1647 faces: the outcome with its solid, and the study |
| `crease-print-form.brep.gz` | its editable form, 44.15 g, 259 faces |
| `crease-pair-solid.FCStd` | pair, outcome 1, 45.05 g, 1540 faces: the same |
| `crease-pair-form.brep.gz` | its editable form, 44.94 g, 238 faces |

The solid: `LOOK_FILE=crease-print-solid.FCStd LOOK_COARSE=1`, then as in `settle_look.py`. The form, held and loaded the same: also `LOOK_BREP=crease-print-form.brep.gz`. In a program of one's own: `generative.solid_of(doc.getObject("GenOutcome"))` is the solid.

Mesh 1 must give: print's solid 42381 nodes, its form 38541; pair's solid 44226. Places: print (39.67, 6.98, 0.99) and (40.95, 6.08, 1.33); pair (10.03, -9.58, 7.12). `settle-*-trial1.txt`: the first trial of the crease rule (dfb7fa3f1ba).
