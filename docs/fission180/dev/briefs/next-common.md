# Shape Optimization, Generative Design, Electronics Cooling: the shared plan (2026-12-23)

Branch `next/generative`, from `track/all`; for the release after 0.1.0-beta.6.0. The rules of
[tracks.md](tracks.md) hold (spec first, no faked feature, license check, AI tools, undo, save and reopen, docs, headless
tests, numbers from outside as proof). Nothing new after Thursday 2026-12-24 12:00 Pacific (20:00 UTC); everything
stops at 17:00 Pacific (2026-12-25 01:00 UTC).

**Not ours:** `develop`, `Release`, `track/*` (a release is being made there), `next/simulation` (another session: the
nonlinear and event studies), any full build. Files shared with `next/simulation` (`simulation*.py`,
`simulate_actions.py`, `simulate_tools.py`, `ribbon_config.py`): add a line that calls our own module, move nothing.

## Decided for all three

- **No new library.** NumPy, SciPy and VTK are in the program (BSD); Gmsh and CalculiX run as programs of their own.
  No numba, no compiled code. No line copied from a GPL code (published papers and formulas are the source: name them).
- Without SciPy (Quest, Android) the commands are grey with that reason.
- Everything is worked out on a regular grid of cubes ("voxels") by solvers of our own, never on the caller's thread for
  long: a job in stages like `simulation.Job` (progress, Cancel, the last result stays when it stops).
- Until a feature works from the ribbon to the exported file **and** its benchmarks pass, its card or command stays
  grey with the reason.
- **No optimized part is called finished without its check**: the smooth body is solved again with an ordinary Static
  Stress study (Gmsh + CalculiX), with the same loads, constraints and material; that study's safety factor and
  movement are what the person sees, next to the target. The optimizer's own estimate is never shown as the strength.

## The pieces and who owns them

| Piece | Files (`src/Mod/Fission180/fission180/`) | Needs FreeCAD |
|---|---|---|
| **A engine** | `voxel_core.py` (Grid, Problem), `voxel_fem_core.py`, `shape_opt_core.py`, `shape_make_core.py` (3D print and milling rules) | no |
| **B body** | `voxelize_core.py`, `voxel_body_core.py` (density to a smooth closed mesh), `voxel_solid.py` (mesh to an editable solid or form) | the last one |
| **C Shape Optimization** | `shape_study.py`, `shape_study_core.py`, `shape_study_ui.py`, AI, help | yes |
| **D air** | `air_core.py` (flow), `air_heat_core.py` (heat in solids and air), `air_grid_core.py` | no |
| **E Electronics Cooling** | `cooling.py`, `cooling_core.py`, `cooling_ui.py`, `cooling_view.py`, AI, help | yes |
| **F Generative Design** | `generative.py`, `generative_core.py`, `generative_ui.py`, `generative_view.py`, AI, help | yes |

## The contract between A, B, C and F (mm, N, MPa, tonne)

`voxel_core.py` (A writes it first, within the first half hour, and pushes it):

```python
class Grid:      # origin (3,), step h (one number, cubes), shape (nx, ny, nz)
    # cells are arrays [i, j, k] (x, y, z), cell (i,j,k) spans origin + h*(i..i+1, ...)
    # nodes are arrays [nx+1, ny+1, nz+1]; node_index(i, j, k) = flat C order
    def centers(self); def nodes(self); def node_index(self, ijk)
class Case:      # one load case: name, weight
    # nodes (m,) flat indices, forces (m, 3) N;  held (n,) flat indices, axes (n, 3) bool, moved (n, 3) mm
class Problem:   # grid; design, keep (bool cells; neither = never material); e, nu, density, yield_; cases
class Options:   # goal "stiff" | "light"; part (0..1 of the design + keep volume that stays) or mass;
    # thinnest (mm); mirror (bool, bool, bool) with planes (3,); make: None | Print(up, angle) | Mill(ways, tool, depth);
    # rounds, seed
class Result:    # density (float cells 0..1), history [(round, compliance, part, change)], compliance, part, stress
class Stopped(Exception)
```
`shape_opt_core.optimize(problem, options, progress=None) -> Result`; `progress(fraction, words, density)` returns False to
stop. `voxel_fem_core.solve(problem, density) -> movements, stress per case`.

`voxelize_core.py` (B): `voxelize(points, triangles, h, pad=0, origin=None) -> (Grid, filled)` (part of each cell inside, 0..1);
`face_nodes(grid, points, triangles) -> (nodes, area shares)`; `near(grid, points, triangles, distance) -> bool cells`.

`voxel_body_core.py` (B): `body(grid, density, inside=(points, triangles), keep=[(points, triangles), ...], volume=None,
smooth=..., progress=None) -> (points, triangles, facts)`: one closed mesh, no crossing triangles, no loose pieces; where it meets
the original body's surface or a kept area it lies on it (within 0.02 mm at a bolt face); the volume asked for within 1 %.

## Working together

- One worktree and one branch each: `next/gen-<piece letter>`, from `next/generative`. Push there; the coordinator joins them.
  Take in `origin/next/generative` when told of something you need. Commit every working step, `[skip ci]` in the
  message, push at least every hour.
- **Heavy work waits its turn:** start whatever takes more than 20 seconds of a core (FreeCAD, solvers, test suites) with
  `/tmp/claude-0/s/378900861726/scratchpad/bin/heavy <command>` (two places for everybody, niced). Benchmarks have a quick form
  (about a minute, in the tests) and a fine form (`--fine`, run now and then, its numbers in the docs).
- FreeCAD is unpacked in `/home/user/Fission-180/.fission180-cache/freecad` (`run_tests.sh --freecad` that folder;
  `squashfs-root/AppRun freecadcmd`, `AppRun python`). Do not download it again.
- Plain language in everything Luca reads: Luca is a beginner. Use "they" for Luca in anything you write.
