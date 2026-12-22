# `rectangular_pattern`: Rectangular pattern

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CREATE > Pattern > Rectangular Pattern. Category: Create (SOLID). Changes the design (one undo step). Its undo step is named like "AI: Rectangular pattern". Needs a solid body.
It builds the design step(s) `rectangular_pattern` (the golden models' step language).

## What it does

Fusion's Rectangular Pattern dialog: repeat features (step ids), faces or the whole body in rows. direction X | Y | Z, or {"edge": selector} / {"face": selector} (along a straight edge, or a flat face's normal); quantity (copies, the original counted); distance with distribution extent (the whole span) or spacing (between copies); direction_type one | symmetric; a second direction with direction2, quantity2, distance2, direction_type2; suppressed: copies left out. (rules: [expressions](fission180://docs/tools.md#help-expressions)) All lengths are in millimetres (mm) and all angles in degrees. A length may also be given as a text with its unit, as a person types it ("1 1/2 in", "3/4 in", "38 mm"); a text without a unit is in the design's units (get_design: design_units).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `features` | array of strings |  |  | at least 1 item(s) | Pattern Type Features: the steps to repeat |
| `faces` | object |  |  |  | Pattern Type Faces: faces of the part to repeat (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `body` | boolean |  |  |  | Pattern Type Bodies: the whole current body (the copies are new bodies) |
| `bodies` | array of strings |  |  | at least 1 item(s) | Pattern Type Bodies of several bodies at once: a step id in each body (one step, every body copied; Mirror join: each body joined with its own mirror image) |
| `expressions` | object |  |  |  | {field: formula}: a parameter or formula typed in a field (it keeps driving it) |
| `suppressed` | array of integers |  |  |  | copies left out, by their number among the copies (Suppression) |
| `compute` | `optimized` \| `identical` \| `adjust` |  |  |  | Compute Option |
| `direction` (required) | string or object |  |  |  | X, Y, Z or a pick |
| `quantity` | integer | count | `2` | >= 1 |  |
| `distance` | number or string |  | `20` |  | span or spacing (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `distribution` | `extent` \| `spacing` |  | `"extent"` |  |  |
| `direction_type` | `one` \| `symmetric` |  | `"one"` |  |  |
| `direction2` | string or object |  |  |  | X, Y, Z or a pick |
| `quantity2` | integer | count |  | >= 1 |  |
| `distance2` | number or string |  |  |  | (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `direction_type2` | `one` \| `symmetric` |  |  |  |  |
| `name` | string |  |  |  | a descriptive name for the new body (several: numbered), e.g. "Base plate" (required in effect: unnamed bodies and sketches must be renamed before the next change) |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Without a solid body: `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Called without arguments, the arguments are refused before anything runs: `Not done: direction is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.

## Example 1: three bosses spread over 40 mm

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [10, 20, 5]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch2", "distance": 5}}
]
```

The call:

```json
{"tool": "rectangular_pattern", "args": {"features": ["Extrude2"], "direction": "X", "quantity": 3, "distance": 40, "distribution": "extent"}}
```

The answer:

```text
Done: AI: Rectangular pattern. Its id is 'Pattern1'. Bodies now: Body1: 25178.1 mm3, 60 x 40 x 15 mm from (0, 0, 0). The pattern: 3 in a row, 20 mm apart (40 mm from first to last).
```

## More argument examples

- four copies spread over 60 mm along X:
  `{"features": ["Extrude2"], "direction": "X", "quantity": 4, "distance": 60, "distribution": "extent"}`

## See also

- Recipe: [a mesh (STL, OBJ, 3MF, a scan) into a solid](fission180://docs/recipes/mesh-to-solid.md)
- Recipe: [parametric mounting plate](fission180://docs/recipes/parametric-plate.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `book_pattern_bodies_follow_quantity`, `book_pattern_repeats_split_face`, `deep_edit_pi5_case`, `mirror_hole_and_its_pattern`, `modify2_pattern_adjust_to_slope`, `modify2_pattern_identical_to_slope`, `modify2_pattern_multibody_cut`, `pattern_adjust_hole_to_slope`, `pattern_adjust_post_and_round`, `pattern_bodies_in_moved_component`, `pattern_bodies_move_original_after`, `pattern_bodies_rect_new` and 10 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
