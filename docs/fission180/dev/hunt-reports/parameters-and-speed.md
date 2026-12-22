# Parameters and recompute speed (parity round, 2026-12-22)

Branch `parity/timeline`.

## Next

1. **Needs a full build: the C++ patch below.** Compiled and compared since: `fast-timeline.md` has the patch
   file and the results.
2. A sketch pattern's Quantity that follows a parameter (see "Not done").
3. Text parameters: in an `if` (`Material = 'Steel'`), and the text of a sketch as a model parameter.

## Needs a full build: long timelines get slower with every step

A step moves its base into its own place and back. When that place is the origin (nearly always)
nothing moves, but OpenCASCADE adds an entry for "no move" to a list on every face. The entries
never cancel: at step 80 every face carries well over 100, and every look at a face walks through them
(seen in the stack of a running rebuild: `TopLoc_Location::Multiplied` over 100 deep).

The patch, two functions of FreeCAD's Part module (**the file to apply, slightly different, is in `fast-timeline.md`**):

```cpp
// src/Mod/Part/App/PartFeature.cpp, Feature::getLocation(), after `pl` is read
    // FISSION180: "no move" is no location: an identity one is added to every face, step after step
    if (pl.isIdentity()) {
        return TopLoc_Location();
    }

// src/Mod/Part/App/TopoShape.cpp, first lines of TopoShape::setTransform()
    // FISSION180: as in Feature::getLocation()
    if (rclTrf == Base::Matrix4D()) {
        _Shape.Location(TopLoc_Location());
        return;
    }
```

Measured (one run each, some with other tests running beside; take the times as rough) without a build: a small library loaded before the test FreeCAD left out exactly these entries,
for these two callers only (150 steps), or for every caller (90 and 400 steps; the same times at 150).
The patch itself has not been compiled, and no golden model has been run with it: that comes first.
It adds an entry in `core-patches.md` when it goes in.

| Timeline (a plate, bosses, holes, fillets) | now | with the patch |
|---|---:|---:|
| 90 steps, a change at the start | 4.9 s | 1.0 s |
| 150 steps, built from nothing | 31 s | 3.8 s |
| 150 steps, a change at the start | 30-34 s | 2.3 s |
| 400 steps, built from nothing | not finished in 10 minutes | 20 s |
| 400 steps, a change at the start / middle / end | - | 19 s / 16 s / 0.12 s |

## Built

- **Only what depends on a changed parameter is computed** (`params_recompute.py`). FreeCAD keeps all
  parameters in one object: one of them changed, or only a comment or a star, computed every step that
  uses any parameter, and all the steps after those. Now the values the steps hold are compared with
  what their formulas give before each recompute.

  | 50 steps | before | now | steps computed |
  |---|---:|---:|---:|
  | a change at the start | 1.2 s | 1.2 s | all (they depend on it) |
  | in the middle | 1.2 s | 0.9 s | 15 of 29 objects |
  | at the end | 1.2 s | 0.15 s | 3 |
  | a parameter nothing uses | 1.3 s | 0.00 s | 0 |

  **Proof that nothing is missed:** in 681 of the golden models up to three sizes were tied to a
  parameter, changed by 1 % and back, and measured; then everything was touched, computed again and
  measured: 3862 comparisons, no difference (`params_recompute_check.py`; with the fix broken on purpose
  it reports differences). The other models have no size to tie. The unit test does every 12th model.

  At 150 steps every one of these took about 30 s before. Memory is the same (within 5 MB at 50 steps).
  It is off for a parameter worked out from a size of the design (`d6 * 2`): FreeCAD's order is
  needed there, and everything is computed as before. FreeCAD without a window never says that a
  recompute begins, so it works in the app, not in scripts without a window.
- **Text parameters** (Unit: Text): `'Rev ' + Version`, used in a sketch's Text and in each other;
  derived into other designs; in the CSV file of `develop`; for the AI (`set_parameter` with unit text).
- **Functions**: `and`, `or`, `not`, `sign`, `if` with conditions; `log` is base 10 and `ln` natural
  (`log` was the natural one). Formulas made before keep their value and are shown as `ln`. That Fusion's
  `log` is base 10 is **likely, not confirmed**: its help lists `ln` and `log` separately.
- **Names with accents** (Größe, Δx) everywhere a parameter can be named.
- **Formulas in two more boxes**: the plane along a path (Distance 0 to 1), the surface chamfer's angle.
  That angle and the surface fillet's End Radius are in Change Parameters.

## Fixed

- A parameter used in a sketch's Text could be deleted, and the Text did not follow its new name.
- A Text that was only a parameter's name did not change with it; one called N, W or with an accent
  was not found.
- The first formula of a design read 0 until the next recompute, and its division by 0 was not refused.
- "Cannot be worked out from itself" says the way round: "Cc uses Bb, Bb uses Aa".
- A root of a length and an empty value are refused in plain words.
- A condition inside a condition changed its meaning when the design was opened again: refused.
- A derived parameter in inches was shown in mm.
- From the task before: after an Undo that left nothing to rebuild, a sketch whose face was back stayed
  yellow (`timeline_undo_hunt` found it).

## Closed already

Export and Import as CSV, and Redefine Sketch Plane: another session had both on `develop` before
this branch was merged. Theirs stay, mine are gone; their CSV carries text parameters now, and a sketch
whose face was gone loses its warning when it is put on another one. Their import does the rows it can
and names the others; mine showed what each row would do first and took all or nothing. An idea for later.

Favourites, units mixed in one formula, `;` and `,`, unknown names with a hint, d-names, rename of
model parameters, `Name = value`: worked, checked again (`docs/fission180/parity/parameters.md`).

## Not done, not confirmed

- Boxes that still take only a number, on purpose: a sketch pattern's Quantity (its copies are plain sketch
  curves: another quantity means drawing and tying them again) and the isocurve's boxes (a display, no step of
  the design; whether Fusion takes parameters there: not found).
- The Pipe's Distance and the text's Character Spacing are not listed in Change Parameters (their dialogs show
  the formula).
- `random()` is refused (every recompute would give another part). `1 micron` and the constant `E` are
  not known. `Width + N` reads N as millimetres.
- A sketch text pasted into another design does not bring the parameters it names.
- A parameter renamed in its source design is reported as gone by the Derive, which keeps its value.
- Whether Fusion takes a text without quotes, and what it does with a text in an `if`: not found.

## Added later the same day

The Pipe's Distance, the Start Point of a Pattern on Path and a text's Character Spacing take a parameter or a
formula (the fillet's radius point did already, from another branch). A Pipe Distance or Start Point that a
parameter drives past its range fails the step with the reason; a Start Point below 0 used to mean "nearest the
objects", a Distance over 1 the whole path, both without a word. New scenario: `params_share_boxes` (41 checks).
Run with it: all golden models (725 pass, 2 expected failures, 1 error: `hardware_button_head_m4`, which plain
`develop` 7c95e7df2f has too), 313 unit tests OK, 16 pipe, pattern, text and parameter scenarios passed.

## Tests run

After the first merge of `develop`:

- All golden models: `{'pass': 242, 'xfail': 1}`, `{'pass': 242, 'xfail': 1}`, `{'pass': 242}` (three parts).
- Unit tests in real FreeCAD: `Ran 67 tests in 232.086s OK`; the 12 parameter, text and browser modules:
  every test passed.
- Scenarios, all passed: book_params_dialog (93), book_params_units (157), browser_more (86),
  browser_stranger (67), params_more_boxes (17), params_text (10), timeline_undo_hunt (80), misc_derive
  (77), dimension_names_formulas (21), params_dialog_made (25), sketch_text_basic (44), sketch_text_edit
  (58), sketch_value_new_params (79).
- The full comparison on every golden model: `recompute done 1290 228`, `1278 224`, `1294 229`, run
  **before** that merge.

After the second merge (40 more commits, no conflict): `Ran 153 tests in 46.891s OK`, params_text and
params_more_boxes passed. The golden models and the other scenarios were not run again on it. The whole
unit suite and all scenarios were not run: that is for GitHub.

After merging this branch run `tools/fission180/parity.py` and `make_ai_docs.py`: the AI's
`set_parameter` text changed, and the generated files are not committed here.

## Change list

- Change Parameters has text parameters (Unit: Text).
- Changing a parameter only rebuilds the steps that use it.
- New functions in formulas: and, or, not, sign; log is now base 10 (ln is the natural one).
- Parameter names may have accents.
- Sketch texts follow a parameter that is renamed.
- A parameter or formula works in the Pipe's Distance, Pattern on Path's Start Point and a text's Character Spacing.
- A sketch whose face is gone goes on a newly picked face from any dialog.
- Design Advice and the AI's design overview are much faster with many equal bodies or components.
