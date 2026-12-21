# Hunt report: patterns-construct (2026-12-21)

Branch `hunt/patterns-construct`. Area: Rectangular, Circular and Path patterns, Mirror and every
CONSTRUCT tool. Every bug below was first shown by a check that failed on `develop`
(`origin/develop` 20ace318, in a second worktree) and passes here. The checks:

- `Fission180Tests/headless/patterns_construct_hunt_check.py` (103 checks, parts A to J), run by
  `Fission180Tests/unit/test_patterns_construct_hunt_freecad.py`.
- GUI scenario `patterns_hunt_values` (29 checks): careless values in the dialog.

## Fixed

| | What went wrong, and how to see it | Cause | Commit | Check |
|---|---|---|---|---|
| 1 | Make an axis on a face where you click (or a tangent plane, or a plane at an angle), then move and turn the part: at the next rebuild the axis stands far off the part, the angled plane leans the other way. | The clicked point and "up" were kept in design coordinates, not with the part. | 75a4a66b | A |
| 2 | Pattern distance follows a parameter; the parameter goes from 20 to -20: the pattern fails ("Pattern length too small"). An angle that goes to -90 still turns the +90 way. | FreeCAD's sizes are never negative; the direction was fixed when OK was pressed. | 75a4a66b | B |
| 3 | A Symmetric pattern, then a new quantity or spacing in Change Parameters: the copies land in wrong, uneven places, without a word (spacing 30 gave 0, 20, 30, 60). It also showed 5 for a quantity of 3, and 20 for a distance of -20. | Change Parameters wrote into FreeCAD's own properties, which are not the dialog's fields. New `pattern_sizes.py`. | 75a4a66b | C |
| 4 | Pattern of bodies or components, new quantity in Change Parameters: the number of copies did not change. | Only the dialog made or removed copies. | 75a4a66b | D |
| 5 | A pattern that follows a parameter, the parameter renamed, the pattern opened and OK pressed: it no longer follows anything. A formula changed in Change Parameters was not shown in the dialog, and OK put the old one back. | The dialog used the text typed long ago. | 75a4a66b | E |
| 6 | Pattern on Path along an arc that crosses the right-hand side of its circle: starts at the arc's end instead of at the object, or says "runs off the end". | The point's place on the circle was not brought into the arc's range. | 75a4a66b | F |
| 7 | A part that starts with a Box or Cylinder placed off the origin; a pattern of quantity 1, or with every copy left out, or while its light preview shows: the whole part jumps to the origin. The same for a Remove step, a failed step, and a cut across bodies whose own step is off or that uses the body up. | FreeCAD drops the placement of a shape a step passes on unchanged. | 262f758f | G |
| 8 | Mirror or pattern with a plane, axis, edge or path of another component that stands somewhere else: the copies land in the wrong place, without a word. | The reference was read as if it were in the patterned body. It is now kept as it stood when picked, so later moves do not change the pattern. | a03144d8 | H |
| 9 | Point at Edge and Plane with a circle that lies in the plane: some point of the circle. Now refused with the reason. | Every point of it "crosses". | 3085e9cd | I |
| 10 | The AI's `pattern_edit` with a plain distance or quantity on a pattern that follows a parameter: nothing changed. | The formula stayed and won. | c84397c0 | J |

Outside the area: `parameters.py` (3, 4, 5), `remove.py`, `bodies.py`, `extrude_bodies.py`,
`primitive_bodies.py` (7), `modify_bodies.py` (8, the joined mirror of several bodies).

## What changes for designs made before

- 1: a construction whose part was moved after it was made goes back to where it was made on the part.
- 8: a pattern saved before keeps its (wrong) result until the reference is picked again: nothing
  jumps on opening. Picking the very same reference again keeps it too: pick another one first.
- 2, 3: an old pattern gets the new behaviour once its dialog's OK is pressed or its size is changed.

## Found, not fixed

- **A construction or later step on a copy that goes away** (quantity 4 to 2, the axis was on copy
  3): it jumps to another copy instead of saying that it lost its face. FreeCAD hands on a face with
  the same number. The same weakness reaches every step that uses a face; too wide for a small fix.
- **Pattern on Path around a whole closed path with Extent**: a distance equal to the path's length
  puts the last copy on the first. I do not know what Fusion does there, so I left it.
- **An angle parameter above 360**: the dialog refuses more than 360, a parameter may still give it
  and the copies then go round more than once.
- **A size that follows a parameter which becomes 0**: the pattern fails, as it should, but says
  "Pattern length too small" (FreeCAD's words).
- **Leaving copies out, then changing the quantity of a two-direction pattern**: the copies left out
  are kept by number, so others may be left out afterwards.
- `run_tests.sh` started twice at the same moment prints "mv: cannot stat AppRun-fission180-tests.tmp"
  (both write the same file). Harmless in my runs; start them a few seconds apart.

## Not reproduced (tried, right)

Counts, places and volumes against hand calculation: 32 mixes of two directions, one way /
symmetric, spacing / extent; full, angle and symmetric circles, also minus 90 and 360; copies that
overlap or just touch; copies that leave the part; features picked in the wrong order or twice; a
pattern of a pattern; a mirror of a mirror; a body pattern of a body pattern; 684 holes; the original
edited, suppressed or deleted (features and faces); Undo, Redo, save and open again. All 19
CONSTRUCT tools: wrong picks, the same pick twice, parallel or crossed lines, 0, negative and huge
values, positions past the path's ends, a ball, a torus, a cone, a cylinder lying down, references
that move or are deleted.

## Tests run

On `develop` 93f1a136, which already holds all the fixes above (merged by the parent as 2161e6c1):

- The area's 69 GUI scenarios (patterns, Mirror, constructions, parameters, inspect_qa...): 69 PASS.
- 502 unit tests of the area and the modules changed: `Ran 502 tests in 212.146s`, `OK`.
- `golden summary: {'pass': 720, 'xfail': 2}`
- `headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing`
- `docs summary: 259 items, 8 failed, 1964 calls`: **red.** get_sketch, sketch_constraint,
  sketch_dimension, sketch_delete, sketch_polygon, set_parameter, cam_post and sketches.md line 112:
  answers that differ from the recorded ones. None is about patterns or constructions; judging by
  their text they follow from the AI, sketch and manufacture hunts (I did not trace each one). They
  need recording again after the merges (`FISSION180_DOCS_RECORD=1`, then `make_ai_docs.py`);
  sketches.md line 112 is written by hand and needs new text.
- `agent summary: 81 checks, 0 failed`; `rebuild summary: 6 parts, 178 checks, 0 failed`;
  `rebuild-mcp summary: 15 checks, 0 failed`; `recognize summary: 71 parts, 0 failed`

The whole unit suite ran once, on 2161e6c1: `Ran 6845 tests in 1841.735s`,
`FAILED (failures=2, skipped=24)`. Both failures were `test_edge_kinds_freecad` (an AI revolve,
"Wires are not coplanar"). It failed the same way on `develop` before this branch was merged
(4b0adb51), passed on this branch alone (cdd512f0) and passes again on 93f1a136. The whole suite was
not run again on 93f1a136.

## Change list

- Construction planes and axes stay on their part when you move or turn it.
- A pattern follows its parameter backwards too when the parameter becomes negative.
- Change Parameters shows a pattern's own Quantity, Distance and Angle, and changing them keeps
  symmetric patterns symmetric and makes the right number of bodies or components.
- Renaming a parameter no longer breaks the patterns that use it.
- Pattern on Path starts at the object on every arc.
- A pattern with a quantity of 1 (or with every copy left out) no longer moves the part.
- Mirror and patterns work with planes, axes, edges and paths of other components, wherever those
  stand.
- Point at Edge and Plane says so when the curve lies in the plane.
- The AI can give a pattern a plain number in place of a formula.
