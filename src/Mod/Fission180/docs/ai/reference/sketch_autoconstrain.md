# `sketch_autoconstrain`: AutoConstrain

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SKETCH > CONSTRAINTS > AutoConstrain. Category: Sketch. Changes the design (one undo step). Its undo step is named like "AI: AutoConstrain". Needs an open design.

## What it does

Find the constraints and dimensions a sketch still misses and add them in one step: ends that meet are joined, level and upright lines, smooth joints, equal circles and rows of holes are kept, then the sizes and places that are left get dimensions, until nothing can move. What the sketch has stays, no curve moves (unless tolerance is given). result picks how it is measured: best (default: the fewest dimensions), sizes (lengths, then places), datum (every place from the datum), symmetric (halves held alike; only when the drawing is). datum: the point places are measured from (default the sketch origin). tolerance: Modify Geometry, how far (mm) curves may move so that nearly level lines become level and ends that nearly meet are joined. preview true lists the results and changes nothing. Sizes do not hold a spline's middle: the answer names it; fix_splines true fixes it in place. Use it on a sketch drawn with add_to_sketch or taken from an SVG / DXF, before extruding.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `sketch` (required) | string |  |  |  | the sketch |
| `result` | `best` \| `sizes` \| `datum` \| `symmetric` |  | `"best"` |  | which result |
| `datum` | object |  |  |  | a curve, or one of its points |
| `datum.curve` (required) | integer |  |  |  | the curve's index (get_sketch); -1 the sketch's x axis, -2 its y axis; the origin is curve -1 point start; -3, -4... projected curves (their as_curve) |
| `datum.point` | `start` \| `end` \| `center` \| `whole` |  | `"whole"` |  | which point of it (whole: the curve itself) |
| `tolerance` | number or string |  |  | >= 0, <= 5 | Modify Geometry's tolerance in mm (0: no curve moves) |
| `fix_splines` | boolean |  | `false` |  | fix a spline that stays free where it is |
| `preview` | boolean |  | `false` |  | list the results, change nothing |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: sketch is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: what it would add (nothing is changed yet)

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "dimensions": "none", "geometry": [{"polyline": [[0, 0], [40, 2], [40, 30]]}]}}
]
```

The call:

```json
{"tool": "sketch_autoconstrain", "args": {"sketch": "Sketch1", "preview": true}}
```

The answer:

```text
AutoConstrain could add to Sketch1 (nothing is changed): sizes: 0 constraints, 3 dimensions. Fully constrained. datum: 0 constraints, 3 dimensions. Fully constrained. No solid body yet.
```

## Example 2: the constraints and dimensions the lines still miss, in one step

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "dimensions": "none", "geometry": [{"polyline": [[0, 0], [40, 2], [40, 30]]}]}}
]
```

The call:

```json
{"tool": "sketch_autoconstrain", "args": {"sketch": "Sketch1"}}
```

The answer:

```text
Done: AutoConstrain (sizes): 0 constraints, 3 dimensions. Fully constrained. No solid body yet.
```

## More argument examples

- what AutoConstrain would add to Sketch1:
  `{"sketch": "Sketch1", "preview": true}`
- constrain and dimension Sketch1 fully:
  `{"sketch": "Sketch1"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
