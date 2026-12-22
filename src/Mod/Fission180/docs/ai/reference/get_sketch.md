# `get_sketch`: Get sketch

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: BROWSER > Sketches (and the Sketch Palette). Category: Sketch. Read-only. Needs an open design.

## What it does

Read a sketch: its plane and placement (origin, x_axis, y_axis and normal: the side its offset counts, +Y for a sketch on XZ, as in Fusion; own_normal when the normal it is saved with differs, -Y on XZ; extrudes_toward: where a new extrude's positive distance goes, the normal unless an older extrude of it went the other way), every curve by index (type, points, radius, construction or not), every constraint by index (type, name, the curves it ties, its value for dimensions, driving or not, and for an unnamed dimension its parameter: the name Change Parameters and formulas use, d7), how many degrees of freedom are left (0: fully constrained, Fusion's padlock), the constraints that conflict or are redundant, and its closed areas (with a point inside each, for regions). Use the indexes in sketch_constraint, sketch_dimension, set_sketch_dimension and sketch_delete. Indexes count from 0; a sketch's message in get_timeline / get_design names its bad constraints by these same indexes, e.g. "(constraints 58 and 59)". A sketch with projected (purple) curves lists them under projected (index, type, what they come from, whether they make profiles); one with 3D curves that follow the model (Include 3D Geometry's, Project to Surface's, Isoparametric) lists them under kept_curves by name ("IncludedCurves.Edge2"). sketch_delete and sketch_break_link take both.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `sketch` (required) | string |  |  |  | the sketch to read |
| `start` | integer |  | `0` | >= 0 | of a big sketch: begin at this curve and constraint |
| `limit` | integer |  | `80` | >= 1 | at most this many of each |

## Answer

A plain sentence, then JSON with: `id`, `label`, `placement`, `extrudes_toward`, `geometry`, `constraints`, `on`, `solver`, `degrees_of_freedom`, `fully_constrained`, `closed_areas`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: sketch is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: its curves

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}}
]
```

The call:

```json
{"tool": "get_sketch", "args": {"sketch": "Sketch1"}}
```

The answer:

```text
{"id":"Sketch1",
"label":"Sketch1",
"placement":{"origin":[0,0,0],"normal":[0,0,1],"x_axis":[1,0,0],"y_axis":[0,1,0]},
"extrudes_toward":[0,0,1],
"geometry":[
{"index":0,"type":"LineSegment","start":[0,0],"end":[60,0],"length":60},
{"index":1,"type":"LineSegment","start":[60,0],"end":[60,40],"length":40},
{"index":2,"type":"LineSegment","start":[60,40],"end":[0,40],"length":60},
{"index":3,"type":"LineSegment","start":[0,40],"end":[0,0],"length":40}],
"constraints":[
{"index":0,"type":"Coincident","items":[{"curve":0,"point":"end"},{"curve":1,"point":"start"}]},
{"index":1,"type":"Coincident","items":[{"curve":1,"point":"end"},{"curve":2,"point":"start"}]},
{"index":2,"type":"Coincident","items":[{"curve":2,"point":"end"},{"curve":3,"point":"start"}]},
{"index":3,"type":"Coincident","items":[{"curve":3,"point":"end"},{"curve":0,"point":"start"}]},
{"index":4,"type":"Horizontal","items":[{"curve":0,"point":"whole"}]},
{"index":5,"type":"Horizontal","items":[{"curve":2,"point":"whole"}]},
{"index":6,"type":"Vertical","items":[{"curve":1,"point":"whole"}]},
{"index":7,"type":"Vertical","items":[{"curve":3,"point":"whole"}]},
{"index":8,"type":"DistanceX","name":"base.width","items":[{"curve":0,"point":"start"},{"curve":0,"point":"end"}],"value":60},
{"index":9,"type":"DistanceY","name":"base.height","items":[{"curve":1,"point":"start"},{"curve":1,"point":"end"}],"value":40},
{"index":10,"type":"DistanceX","name":"base.x","items":[{"curve":-1,"point":"start"},{"curve":0,"point":"start"}],"value":0},
{"index":11,"type":"DistanceY","name":"base.y","items":[{"curve":-1,"point":"start"},{"curve":0,"point":"start"}],"value":0}],
"on":["XY-plane"],
"solver":"solved",
"degrees_of_freedom":0,
"fully_constrained":true,
"closed_areas":[{"area_mm2":2400,"point_inside":[20,26.666667]}]}
```

## More argument examples

- curves, constraints and areas of Sketch1:
  `{"sketch": "Sketch1"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
