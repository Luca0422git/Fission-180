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

The full suites are running; the results come with the next commit.

How the test program differs from a real build: only Part, PartDesign and Sketcher are compiled from our source, on Linux; the
rest is the stock FreeCAD 1.1.4. For that, core patch 25's four new members were kept outside its class
(stock TechDraw expects the old size, and every drawing crashed). A real build compiles all of it together.
