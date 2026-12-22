# `flat_pattern`: Create flat pattern

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SHEET METAL > CREATE > Create Flat Pattern. Category: Sheet metal. Changes the design (one undo step). Its undo step is named like "AI: Create flat pattern". Needs a solid body.
It builds the design step(s) `sf_flat_pattern` (the golden models' step language).

## What it does

Fusion's Create Flat Pattern: lay a sheet metal body (body; default the active one) flat from a stationary face, every bend developed with the rule's K factor; the flat pattern follows later changes of the folded part (one per component). face: a flat face of the sheet, on either side: the piece is the same, seen from that side (it lies on XY facing up, the sheet below z = 0). Another face later: edit_step. Answers the flat size (mm), thickness, K factor and every bend (angle, inside radius, up / down, allowance, its centre line in the flat's XY). export_flat_pattern writes it as DXF.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `face` (required) | object |  |  |  | the stationary face (one) (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `body` | string |  |  |  | the sheet metal body (default: the active one) |

## Answer

A plain sentence, then JSON with: `id`, `label`, `body`, `stationary_face`, `flat_size_mm`, `bbox_mm`, `thickness_mm`, `k_factor`, `volume_mm3`, `openings`, `fold_lines`, `bends`. The example below shows a real one.

## Errors

- Without a solid body: `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Called without arguments, the arguments are refused before anything runs: `Not done: face is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the tray laid flat from its floor

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 50, 30]}]}},
  {"tool": "flange", "args": {"kind": "base", "profile": "Sketch1"}},
  {"tool": "flange", "args": {"kind": "edge", "edges": {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}, "height": 15}}
]
```

The call:

```json
{"tool": "flat_pattern", "args": {"face": {"type": "plane", "normal": [0, 0, 1], "at": {"axis": "z", "value": "min"}, "count": 1}}}
```

The answer:

```text
Done: AI: Create flat pattern. Its id is 'FlatPattern1': flat 78.5239 x 58.5239 mm, 4 bends. The body's size and place are as before.
{"id":"FlatPattern1",
"label":"Flat Pattern",
"body":"Body",
"stationary_face":"Face11",
"flat_size_mm":[78.5239,58.5239],
"bbox_mm":[0,0,-1,78.5239,58.5239,0],
"thickness_mm":1,
"k_factor":0.44,
"volume_mm3":3553.0953,
"openings":{"cut_through":0},
"fold_lines":4,
"bends":[
{"fold_line":1,"angle_deg":90,"inside_radius_mm":1,"direction":"up","allowance_mm":2.261947,"centre_line_mm":[[63.3929,41.7434],[63.3929,16.7805]]},
{"fold_line":2,"angle_deg":90,"inside_radius_mm":1,"direction":"up","allowance_mm":2.261947,"centre_line_mm":[[61.7434,15.131],[16.7805,15.131]]},
{"fold_line":3,"angle_deg":90,"inside_radius_mm":1,"direction":"up","allowance_mm":2.261947,"centre_line_mm":[[15.131,16.7805],[15.131,41.7434]]},
{"fold_line":4,"angle_deg":90,"inside_radius_mm":1,"direction":"up","allowance_mm":2.261947,"centre_line_mm":[[16.7805,43.3929],[61.7434,43.3929]]}]}
```

## More argument examples

- the folded tray laid flat from its floor:
  `{"face": {"type": "plane", "normal": [0, 0, 1], "at": {"axis": "z", "value": "min"}, "count": 1}}`

## See also

- Recipe: [a laser-cut sheet metal bracket and its flat pattern (SHEET METAL)](fission180://docs/recipes/laser-cut-bracket.md)
- Recipe: [a sheet metal box with a lid, and the flat pieces of both (SHEET METAL)](fission180://docs/recipes/sheet-box-with-lid.md)
- Recipe: [a sheet metal drawing with the flat pattern, a bend table and bend notes](fission180://docs/recipes/sheet-metal-drawing.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `sm_flat_bend_box`, `sm_flat_bend_roundtrip`, `sm_flat_contour_flange`, `sm_flat_corner_closure`, `sm_flat_corner_closure_linear_weld`, `sm_flat_corner_closure_tangent`, `sm_flat_edge_flange`, `sm_flat_hem_flat`, `sm_flat_hem_open`, `sm_flat_k_factor`, `sm_flat_l_bracket`, `sm_flat_lofted_brake_angle` and 18 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
