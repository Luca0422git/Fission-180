# `create_curve_sketch`: Create sketch of curves

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CREATE > Create Sketch (lines, arcs, points). Category: Sketch. Changes the design (one undo step). Its undo step is named like "AI: Sketch of curves on XZ". Needs nothing.
It builds the design step(s) `sf_curves` (the golden models' step language).

## What it does

Create a sketch of open curves and points: the paths, rails, guide curves and rib / web curves that sweep, loft, pipe, rib, web, pattern_on_path and split_body use, and points for holes and lofts. Arcs run counter-clockwise from a0 to a1 (degrees); a polyline stays open. Closed shapes (areas) are made with create_sketch. The curves come fully defined, with named dimensions the answer lists (dimensions: none leaves them free; origin measures every point from the sketch's axes). (rules: [sketches](fission180://docs/tools.md#help-sketches)) All lengths are in millimetres (mm) and all angles in degrees. A length may also be given as a text with its unit, as a person types it ("1 1/2 in", "3/4 in", "38 mm"); a text without a unit is in the design's units (get_design: design_units).

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `plane` | `XY` \| `XZ` \| `YZ` |  |  |  |  |
| `offset` | number or string |  | `0` |  | mm along the plane's normal (XZ: +Y, as in Fusion) |
| `face` | object |  |  |  | Instead of plane: the flat face to sketch on (one face). With plane and offset too: on that face, in the plane's axes (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `on` | string |  |  |  | Instead of plane: the id of a construction plane to sketch on |
| `curves` (required) | array of objects |  |  | at least 1 item(s) | the curves and points |
| `dimensions` | `sizes` \| `origin` \| `none` |  | `"sizes"` |  | how outlines are dimensioned: sizes = lengths of their sides; origin = every corner from the sketch's axes (a profile to revolve: radii and heights); none = only joined, still loose (rect, circle and slot always have theirs) |
| `name` | string |  |  |  | a descriptive name for the new sketch: an unnamed body or sketch must be renamed before the next change |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: curves is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.

## Example 1: an open path: a line up and a quarter arc (a sweep path)

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "create_curve_sketch", "args": {"plane": "XZ", "curves": [{"line": [0, 0, 0, 40]}, {"arc": [20, 40, 20, 90, 180]}]}}
```

The answer:

```text
Done: AI: Sketch of curves on XZ. Its id is 'Sketch1': no closed area. No solid body yet. Dimensions of the outline: path.r 20, path.width 20, path.height 60. Its x goes +X, y goes +Z; an extrude goes +Y.
```

## More argument examples

- a sweep path: a straight line up, then a quarter arc:
  `{"plane": "XZ", "curves": [{"line": [0, 0, 0, 40]}, {"arc": [20, 40, 20, 90, 180]}]}`
- two sketch points (hole centres):
  `{"plane": "XY", "curves": [{"point": [10, 10]}, {"point": [30, 10]}]}`

## See also

- Recipe: [sheet-like U bracket (thin extrude with bends)](fission180://docs/recipes/sheet-like-part.md)
- Recipe: [curved panel from a surface patch](fission180://docs/recipes/surface-patch.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `carabiner_full_round`, `extrude_thin_arc_center`, `extrude_thin_open_l`, `sf_loft_centerline_ends`, `sf_loft_centerline_torus`, `sf_loft_cone_point`, `sf_loft_cut_cone`, `sf_loft_ends_dome`, `sf_loft_one_rail`, `sf_loft_rails_ends`, `sf_loft_rails_turning`, `sf_loft_two_rails` and 95 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
