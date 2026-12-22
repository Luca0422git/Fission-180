# `sketch_in_space`: 3D Sketch

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SKETCH PALETTE > 3D Sketch, then Line, 3-Point Arc, Spline, Fillet, the constraints and Sketch Dimension. Category: Sketch. Changes the design (one undo step). Its undo step is named like "AI: 3D Sketch". Needs an open design.

## What it does

Draw and hold curves of a sketch that leave its plane: paths for sweep and pipe, rails for loft (a new sketch for them: create_curve_sketch with one point). Everything given is done in this order as one undo step: curves (a line is joined end to end through all its points), fillets (round the corner two lines make at a point), handles (a spline's tangent handle at a fit point), constraints, dimensions (value: mm, degrees, a parameter or a formula), values (change a dimension by its name), move (points; what is constrained follows), delete. Things are named as the answer and get_sketch (curves_3d) list them: p0 a point, l0 a line, a0 an arc, c0 its centre, h0 a handle, s0 a spline; also O the origin, X Y Z the sketch's axes, XY YZ ZX its planes, and {"face" / "edge": selector, "of": body} of the model. New things get the next numbers. A dimension of two points is their distance (along: one axis only), of a line its length, of a point and a line, plane or face the distance, of two lines or a line and a plane the angle, of an arc its radius. What cannot be met is refused, naming what is in the way. Use the result as a path with the sketch's id, or {"sketch": id, "at": [x, y, z]}.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `sketch` (required) | string |  |  |  | the sketch |
| `curves` | array of objects |  |  |  | curves to draw |
| `fillets` | array of objects |  |  |  | corners to round |
| `handles` | array of objects |  |  |  | tangent handles; end: where the handle ends (its direction and length) |
| `constraints` | array of objects |  |  |  | parallel / perpendicular also take a plane or flat face; coincident a face; symmetric: the two things, then the line or plane between them; curvature: a spline and the line, arc or spline it joins |
| `dimensions` | array of objects |  |  |  |  |
| `values` | object |  |  |  | {dimension name: new value}, for example {"Length1": 30} |
| `move` | array of objects |  |  |  | points to move |
| `delete` | array of string or integers |  |  |  | curves (l0, a0, s0), handles (h0) or constraints by their index |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: sketch is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a pipe path that goes up and turns, its corner rounded

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_curve_sketch", "args": {"plane": "XY", "curves": [{"line": [0, 0, 40, 2]}, {"line": [40, 2, 40, 30]}], "dimensions": "none"}}
]
```

The call:

```json
{"tool": "sketch_in_space", "args": {"sketch": "Sketch1", "curves": [{"line": [[0, 0, 0], [0, 0, 30], [20, 0, 30]]}], "fillets": [{"at": [0, 0, 30], "radius": 5}], "constraints": [{"kind": "parallel", "items": ["l0", "Z"]}, {"kind": "parallel", "items": ["l1", "X"]}]}}
```

The answer:

```text
Done: 3D Sketch in Sketch1: 2 curve(s) drawn, corner rounded, parallel, parallel. 2 way(s) left to move. Curves (edges of Curves3D): l0: Edge1. l1: Edge2. a0: Edge3. No solid body yet.
```

## More argument examples

- a pipe path: 30 up, 25 across, held by its two lengths:
  `{"sketch": "Sketch1", "curves": [{"line": [[0, 0, 0], [0, 0, 30], [20, 0, 30]]}], "constraints": [{"kind": "parallel", "items": ["l0", "Z"]}, {"kind": "parallel", "items": ["l1", "X"]}], "dimensions": [{"items": ["l0"]}, {"items": ["l1"], "value": 25}]}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
