# `set_parameter`: Set parameter

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: MODIFY > Change Parameters (User Parameters, +). Category: Parameters. Changes the design (one undo step). Its undo step is named like "AI: Parameter thickness = 12". Needs nothing.
It builds the design step(s) `parameter` (the golden models' step language).

## What it does

Create or change a user parameter (Fission 180's Change Parameters). value is a number or an expression using other parameters, e.g. "width / 4". unit: mm (default for a number), in, deg..., empty for a plain number, the word text for a text ('Rev ' + version, for a sketch text): the value is in it and the person sees it in it. Everything that uses the parameter updates.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `name` | string |  |  |  | letters, digits and _ |
| `value` | number or string |  |  |  |  |
| `unit` | string |  | `"mm"` |  |  |
| `comment` | string |  |  |  | a note shown in Change Parameters |
| `keep_through` | boolean |  | `false` |  | holes and cuts that went through still do |
| `parameters` | object |  |  |  | several at once, all in unit: {"width": 80, "gap": "width / 4"} |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: name is missing; value is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.

## Example 1: a user parameter

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}}
]
```

The call:

```json
{"tool": "set_parameter", "args": {"name": "thickness", "value": 12, "unit": "mm"}}
```

The answer:

```text
Done: AI: Parameter thickness = 12. The body's size and place are as before. thickness is in mm.
```

## More argument examples

- width follows depth:
  `{"name": "width", "value": "depth * 2", "unit": "mm"}`
- several in one Undo step:
  `{"parameters": {"wall": 3, "gap": "wall / 4"}}`
- several in inches:
  `{"parameters": {"width": 4, "depth": 2.5}, "unit": "in"}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- Recipe: [a real hinge (knuckles, pin, play), on a lid that swings open](fission180://docs/recipes/hinge-with-pin.md)
- Recipe: [a mesh (STL, OBJ, 3MF, a scan) into a solid](fission180://docs/recipes/mesh-to-solid.md)
- Recipe: [parametric mounting plate](fission180://docs/recipes/parametric-plate.md)
- Recipe: [rebuild a part that has no timeline (reverse engineering)](fission180://docs/recipes/reverse-engineer.md)
- Recipe: [a sheet metal box with a lid, and the flat pieces of both (SHEET METAL)](fission180://docs/recipes/sheet-box-with-lid.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `book_pattern_bodies_follow_quantity`, `export_report_design`, `param_driven_box`, `pattern_quantity_parameter`, `pattern_symmetric_parameter`, `sf_box_param_driven`, `sf_coil_param_driven`, `sf_coil_taper_height_pitch_param`, `sf_coil_taper_param_driven`, `sf_coil_taper_rev_pitch_param`, `sf_pipe_param_driven`, `sf_sweep_distance_parameter` and 2 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
