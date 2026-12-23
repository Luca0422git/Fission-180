# `preserve_region`: Preserve region

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP > SHAPE OPTIMIZATION > Preserve Region. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Preserve region". Needs an open design.

## What it does

Material a shape_optimization study must leave as it is. shape faces (default): the picked faces, `depth` mm deep; box, cylinder, sphere: that volume about the one face, hole, edge or corner picked (sizes 0: from the pick). The held and loaded faces are kept anyway (study_settings shape keep_loaded). on: picks as in add_constraint. study: the study's id or name (default the newest). Take one away with edit_study_item.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `on` (required) | array of objects |  |  | at least 1 item(s) | what must stay |
| `shape` | `faces` \| `box` \| `cylinder` \| `sphere` |  | `"faces"` |  | faces with a depth, or a volume about the pick |
| `depth` | number or string |  |  | >= 0 | faces: how deep, mm (0: two cubes) |
| `radius` | number or string |  |  | >= 0 | cylinder, sphere: mm (0: one and a half times the hole's) |
| `length` | number or string |  |  | >= 0 | cylinder: mm (0: as long as the hole) |
| `sizes` | array of 3 numbers | mm |  |  | box: its sizes along X, Y, Z, mm (0: the pick's) |
| `label` | string |  |  |  | its name (default: Preserve Region 1...) |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: on is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## More argument examples

- a ring round a hole stays:
  `{"on": [{"face": {"type": "cylinder", "count": 1}}], "shape": "cylinder"}`
- the top stays, 3 mm deep:
  `{"on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "depth": 3}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
