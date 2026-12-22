# `sketch_constraint`: Sketch constraint

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SKETCH > CONSTRAINTS. Category: Sketch. Changes the design (one undo step). Its undo step is named like "AI: Horizontal constraint". Needs an open design.

## What it does

Add a geometric constraint to a sketch, as Fusion's Constraints panel: coincident (two points, or a point on a curve), horizontal / vertical (a line, or two points), parallel, perpendicular, tangent, equal, collinear (two lines), concentric (two circles or arcs), midpoint (a point and a line or arc), symmetric (two points or curves and the line they mirror about, third), fix / unfix (lock or free a curve or point), point_on (a point on a curve), curvature (Fusion's Curvature: a spline and a line join with matching curvature, G2; with an arc or spline G1 and the answer says so; smooth: plain tangent). items are curves by index (get_sketch) with the point that matters (whole curves for parallel, equal, collinear, concentric, tangent; tangent and perpendicular also take the ends where two curves meet). A constraint that conflicts with the sketch is not added: the answer names the constraints it fights with.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `sketch` (required) | string |  |  |  | the sketch |
| `kind` (required) | `coincident` \| `horizontal` \| `vertical` \| `parallel` \| `perpendicular` \| `tangent` \| `equal` \| `symmetric` \| `concentric` \| `collinear` \| `midpoint` \| `fix` \| `point_on` \| `smooth` \| `curvature` \| `unfix` |  |  |  |  |
| `items` (required) | array of objects |  |  | at least 1 item(s), at most 3 item(s) | the curves / points it ties, in order |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: sketch is missing; kind is missing; items is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.
- A constraint or dimension that conflicts with the sketch, or that the sketch already says, is not added (a new value it cannot take is not set): the answer names the constraints it fights or repeats, as the sketch tools do in the window (`Vertical: not added, it conflicts with the 50 mm dimension 'len' (constraint 1 of Sketch1: ...).`, `..., the 50 mm dimension 'len' already makes it so ...`, `That value does not fit: it conflicts with ...`). See [sketches](fission180://docs/sketches.md#constraints-and-dimensions).

## Example 1: make the first line horizontal

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_curve_sketch", "args": {"plane": "XY", "curves": [{"line": [0, 0, 40, 2]}, {"line": [40, 2, 40, 30]}], "dimensions": "none"}}
]
```

The call:

```json
{"tool": "sketch_constraint", "args": {"sketch": "Sketch1", "kind": "horizontal", "items": [{"curve": 0}]}}
```

The answer:

```text
Done: AI: Horizontal constraint, constraint 3 of Sketch1. Sketch1 has 2 degrees of freedom left (curves still free: 0, 1). No solid body yet.
```

## More argument examples

- make line 0 horizontal:
  `{"sketch": "Sketch1", "kind": "horizontal", "items": [{"curve": 0}]}`
- put circle 4's centre on the sketch origin:
  `{"sketch": "Sketch1", "kind": "coincident", "items": [{"curve": 4, "point": "center"}, {"curve": -1, "point": "start"}]}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
