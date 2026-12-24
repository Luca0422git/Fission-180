# Round 4's chosen bodies, for a new verdict without a new search

Each FCStd: the design, its study (held faces, forces, load cases, material, asked factor) and the outcome with its solid; the bodies put into the design are taken out. Old verdict: the rim rule, without a rule for creases. "finer": the program's own finer meshes, the lowest counts.

| File | Run, commit | Body | Asked | Old verdict | Looked at on finer meshes (safety) |
|---|---|---|---|---|---|
| `again-cut.FCStd` | cut, a036cf94979 | 46.84 g, 65 faces | 2 | 2.352, meets (2.361, finer 2.352) | 2.361, 2.350, 2.359; all at half size 2.371 |
| `again-cut2.FCStd` | cut2, 1a299c96ead | 45.27 g, 62 faces | 2 | 2.351, meets (2.382, finer 2.351) | 2.382, 2.354, 2.362 |
| `again-mill2.FCStd` | mill2, fcc4fedd97e | 46.20 g, 1353 faces | 2 | 2.337, meets (2.337, finer 2.346) | not looked at |
| `again-free2.FCStd` | free2, fcc4fedd97e | 47.15 g, 1738 faces | 2 | 2.340, meets (2.340, finer 2.351) | not looked at |
| `again-gravity.FCStd` | gravity, fcc4fedd97e | 50.31 g, 1386 faces | 2 | 2.368, meets (2.407, finer 2.368) | 2.407, 2.368, 2.415, 2.416 |
| `crease-print-solid.FCStd` | print, 1a299c96ead | 44.22 g, 1647 faces | 2 | 2.038, meets (2.270, 2.053, 2.038) | 2.270, 2.053, 2.040 |
| `crease-pair-solid.FCStd` | pair, outcome 1, 1a299c96ead | 45.05 g, 1540 faces | 2 | 2.095, meets (2.099, finer 2.095) | 2.099, 2.095, 2.075 |
| `again-bracket.FCStd` with `again-bracket-body1.brep.gz` | bracket, first body, fcc4fedd97e | 469.6 g, 2102 faces | 1.1 | 1.102, good (1.102, finer 1.111); 1.088 on 68702e0ff19's mesh | not looked at |

With `settle_look.py`: `LOOK_FILE=again-cut.FCStd LOOK_COARSE=1`. The bracket has no outcome in its file, the body comes on its own: `LOOK_FILE=again-bracket.FCStd LOOK_BREP=again-bracket-body1.brep.gz`, without `LOOK_COARSE`; its first mesh must give 106783 nodes and 1.102.

Shape Optimization: no saved designs were kept. There are three bodies, `shape-settles-light.brep`, `shape-settles-limit.brep`, `shape-settles-sharp.brep` (light and limit: 2 asked; for sharp none was found in the test; safety 2.427, 1.534, 2.913 on the first mesh); their loads come from `shape_study_check.settles('light' | 'limit' | 'sharp')`, which makes the body anew.
