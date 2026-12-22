# `suppress_step`: Suppress / unsuppress

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: TIMELINE > right-click a step > Suppress Features. Category: Timeline (history). Changes the design (one undo step). Its undo step is named like "AI: Suppress". Needs an open design.
It builds the design step(s) `suppress`, `unsuppress` (the golden models' step language).

## What it does

Suppress steps (they stay in the timeline but are skipped, as if they were not there) or bring them back (suppress: false). Steps that depend on them are suppressed with them; the answer names them.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `steps` (required) | array of strings |  |  | at least 1 item(s) | the steps |
| `suppress` | boolean |  | `true` |  |  |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: steps is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: switch the hole off without deleting it

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [30, 20, 4]}]}},
  {"tool": "hole", "args": {"sketch": "Sketch2", "diameter": 8, "through_all": true}}
]
```

The call:

```json
{"tool": "suppress_step", "args": {"steps": ["Hole1"]}}
```

The answer:

```text
Suppressed Hole1. Bodies now: Body1: 24000 mm3, 60 x 40 x 10 mm from (0, 0, 0).
```

## More argument examples

- try the part without the fillet:
  `{"steps": ["Fillet1"]}`

## See also

- Golden models built with its steps (read one with docs_read golden/<id>): `extrude_multi_cut_timeline`, `extrude_multi_join_delete`, `extrude_multi_move`, `hole_second_survives_first`, `plastic2_lip_suppress`, `surface_suppress_patch_trim`, `tl_suppress_boss`, `tl_suppress_first_roundtrip`, `tl_suppress_sketch`
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
