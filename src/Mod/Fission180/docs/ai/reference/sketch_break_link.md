# `sketch_break_link`: Break Link

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SKETCH > select projected curves > right-click > Break Link. Category: Sketch. Changes the design (one undo step). Its undo step is named like "AI: Break Link". Needs an open design.

## What it does

Fusion's Break Link: projected (purple) curves become the sketch's own curves where they are (with the constraints on them; a curve that made no profile becomes a construction curve), kept 3D curves (Include 3D Geometry's, Project to Surface's, Isoparametric) the sketch's own 3D curves. They no longer follow the model; the others stay linked. Indexes move: call get_sketch again before the next edit.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `sketch` (required) | string |  |  |  | the sketch |
| `projected` | array of integers |  |  | at least 1 item(s) | projected (purple) curves by their index in get_sketch's projected list; the other curves of the same face stay projected |
| `kept` | array of strings |  |  | at least 1 item(s) | 3D curves that follow the model (Include 3D Geometry's, Project to Surface's, Isoparametric), one by one |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: sketch is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: one projected edge of the plate's outline becomes the sketch's own line

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_curve_sketch", "args": {"plane": "XY", "offset": 20, "curves": [{"point": [0, 0]}]}},
  {"tool": "sketch_project", "args": {"sketch": "Sketch2", "kind": "project", "faces": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}}}
]
```

The call:

```json
{"tool": "sketch_break_link", "args": {"sketch": "Sketch2", "projected": [0]}}
```

The answer:

```text
Done: Break Link in Sketch2: 1 projected curve(s) became its own curves (curve 1); they no longer follow the model. Indexes have moved: call get_sketch again. Bodies now: Body1: 24000 mm3, 60 x 40 x 10 mm from (0, 0, 0).
```

## More argument examples

- the first projected curve becomes the sketch's own line:
  `{"sketch": "Sketch2", "projected": [0]}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
