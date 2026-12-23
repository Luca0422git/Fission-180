# The compiled changes for the next full build (2026-12-22)

**Nothing compiled is applied on this branch.** The C++ is one file,
[`../patches/core-29-33.patch`](../patches/core-29-33.patch): six files of FreeCAD's Part, PartDesign and Sketcher modules and their
rows in `core-patches.md`. On a branch that gets a full build:

```
git apply docs/fission180/dev/patches/core-29-33.patch
```

The tests are in the branch already: `test_core_patches_freecad` says "skipped: stock program" until it runs on a
program with the patches.

## In

| # | What | Without it |
|---|---|---|
| 29 | "No move" is no entry on every face | a change at the start of 90 steps 5.1 s, with it 1.2 s; 150 steps 20.8 s, with it 3.0 s |
| 30 | Project of a straight spline edge gives a line | a spline: no line dimension or constraint |
| 31 | Splitting a line that has an angle | FreeCAD ends |
| 32 | Thickness refuses two kinds of walls, with the reason | FreeCAD freezes or ends |
| 33 | `component.Shape` is right after Undo, Redo and a cancelled command | the old shape |

- **30 is written anew.** `fix/straight-bspline-edges` (6247528a2b) is not on GitHub any more.
- **32.** A wall as thick as rounds that meet at a corner, and a wall over a fifth of the radius of a half-round block, rib or
  groove. Over 300 sizes were tried, each in a FreeCAD of its own: ribs and grooves crashed from 0.24 of the radius on
  and never up to 0.22, with radii from 2 to 30 mm. All 86 sizes that crashed are refused now. Thinner walls are left as they were.

## Out

- **Refine through merge_faces' guard.** It has to copy the part before every merge: two thirds of the merge's own time, about
  4 % of a rebuild, and neighbouring steps would no longer share their faces (91 % do).
- **Names of Additive Box / Cylinder doubling.** One line fixes it (one name grew to 57 million characters over 14 steps),
  but then a component joined in a linked design no longer followed an edit in place
  (`test_external_components_freecad`). Why was not found. Only steps made by a script are concerned.
- **A name with a dot inside a formula** (`base.width / 2`): not small, not tried.

## Needed no full build: fixed in Python here

- **Print on Windows.** There is no plug-in to add. Since Qt 6 the Windows printers are reached by `Qt6PrintSupport.dll` itself,
  which the bundle has; neither conda-forge's Qt 6.8.3 nor the official wheel has a plug-in for it. Our own check looked for
  its folder and always sent Windows to the PDF. It asks Qt for the printers now. `create_bundle.sh` is unchanged.
  Read from the files of the Windows package, not tried on Windows.
- **Patch with Continuity Curvature.** Core patch 14 has been in every full build for a while, and with it the command
  made a wrong surface without a word: on a ball's opening 28.7 mm high where 20 is right. OpenCASCADE does not reach the curvature on
  a ball, cone or ring, with any setting tried. The bend is measured now and refused with the reason; Tangent works.

## Workarounds in our Python

None had to step aside. `sketch_split.py` stays with patch 31: it also keeps the angle's name and formula. The Shell
dialog never asks FreeCAD's Thickness for the walls of patch 32: it makes its own step.

## Tests on the patched program

Run on the patched program with this branch at aa5328f3b1 (before the last merge of `develop`):

| Suite | Result |
|---|---|
| Unit tests with FreeCAD | 506 run, 1 failure (`test_slow_steps_freecad`) and 1 wrong entry in my list of modules |
| Golden models | 725 pass, 1 error (`hardware_button_head_m4`), 1 known failure, 1 known failure that now passes (`plate_hole_grid`, core patch 4) |
| Headless tools | 1204 calls, 2 failed (`inspect_design`: `ancestorsOfShape` missing) |
| Rebuild | 178 checks, 1 failed (the forged lever's base); through MCP 15, 0 failed |
| Agent, docs, recognize, simulation | 0 failed |
| GUI scenarios | 185 of 185 pass |

Every failure in the table also happens on the stock program, so none comes from these patches.
After merging the newer `develop`, only the core patch, external component and slow step tests were run again:
all pass on both programs (the patch checks are skipped on stock), `test_slow_steps_freecad` now included.

Times in seconds on a quiet machine, stock / patched:

| Part | Build it | Change the start | Change the middle | Change the end |
|---|---|---|---|---|
| 90 steps | 7.8 / 1.8-2.0 | 5.1 / 1.2 | 4.07 / 0.8 | 0.29 / 0.03 |
| 150 steps | 31.7 / 4.2 | 20.8 / 3.0 | 17.5 / 2.1 | 1.41 / 0.09 |

Not proven: Windows, and a build that compiles every module together.

How the test program differs from a real build: only Part, PartDesign and Sketcher are compiled from our source, on Linux; the
rest is the stock FreeCAD 1.1.4. For that, core patch 25's four new members were kept outside its class
(stock TechDraw expects the old size, and every drawing crashed). A real build compiles all of it together.

## Second part: axis letters and gear drawings (patches 34 and 35)

The two C++ leftovers of the joints work, in `docs/fission180/dev/patches/core-34-35.patch` (it goes on top of 29 to 33,
and brings its rows and its checks along: a build with 29 to 33 only would fail them).

| # | What | Before | After |
|---|---|---|---|
| 34 | Opening 300 components (two runs each) | 15.2 to 19.6 s | 11.9 to 12.9 s |
| 35 | A view of four gears, from above / front / tilted | 23.7 / 13.5 / 52 s | 4.0 / 3.0 / 5.5 s |

- **34**: a label's picture is painted once and used again. 30 kinds of label compared: the same pictures.
- **35**: the reports said FreeCAD's hidden-line work was slow. It is not: that takes about 2 s of such a view. The
  minutes went into `findFacesOld`, which measured the exact box of every edge again for every other edge. Compared
  over 25 views (plates with holes, rounds, a ball, a ring, waves, touching boxes, gears): the same lines, and every
  face outline the same to the byte.
- **Interference between two gears: left as it is.** The overlap of an 18 and a 54 tooth gear is 0.6 s inside
  OpenCASCADE, which already uses several cores for it. Nothing small to change there.

On the program with 29 to 35: the 34 patch checks, the 45 drawing tests with FreeCAD and 132 GUI scenarios (drawings, joints,
assemblies, components, measuring, animation) pass. The other suites were not run again for these two.

Not proven: Windows, and patch 34 inside a full build of the window part. Here the one changed file was compiled alone and
loaded in front of the stock one.
