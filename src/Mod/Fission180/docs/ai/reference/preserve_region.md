# `preserve_region`: Preserve region

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP > SHAPE OPTIMIZATION > Preserve Region. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Preserve region". Needs an open design.

## What it does

Material a shape_optimization study must leave as it is. shape faces (default): the picked faces, `depth` mm deep; box, cylinder, sphere: that volume about the one face, hole, edge or corner picked (sizes 0: from the pick). The held and loaded faces are kept anyway (shape keep_loaded). on: picks as in add_constraint. Delete: edit_study_item.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `on` (required) | array of objects |  |  | at least 1 item(s) | what must stay |
| `shape` | `faces` \| `box` \| `cylinder` \| `sphere` |  | `"faces"` |  | faces, or a volume |
| `depth` | number or string |  |  | >= 0 | faces: how deep, mm (0: two cubes) |
| `radius` | number or string |  |  | >= 0 | mm (0: one and a half times the hole's) |
| `length` | number or string |  |  | >= 0 | cylinder: mm (0: as long as the hole) |
| `sizes` | array of 3 numbers | mm |  |  | box: its sizes along X, Y, Z, mm (0: the pick's) |
| `label` | string |  |  |  | its name |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: on is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the top stays, 3 mm deep

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {"type": "shape_optimization"}},
  {"tool": "add_constraint", "args": {"kind": "fixed", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}},
  {"tool": "add_load", "args": {"kind": "force", "on": [{"face": {"normal": [1, 0, 0], "count": 1}}], "magnitude": 200, "direction": "vector", "vector": [0, 0, -1]}},
  {"tool": "study_settings", "args": {"shape": {"percent": 60, "cube": 2.5}}}
]
```

The call:

```json
{"tool": "preserve_region", "args": {"on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "depth": 3}}
```

The answer:

```text
Done: 'Preserve Region 1' (id 'SimItem002') in Study 1 - Shape Optimization: Stays: these faces, 3 mm deep on Body.Face6.
```

## More argument examples

- a ring round a hole stays:
  `{"on": [{"face": {"type": "cylinder", "count": 1}}], "shape": "cylinder"}`
- the top stays, 3 mm deep:
  `{"on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "depth": 3}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
