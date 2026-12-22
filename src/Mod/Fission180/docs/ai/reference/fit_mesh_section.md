# `fit_mesh_section`: Fit curves to mesh section

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SKETCH > CREATE > Fit Curves to Mesh Section. Category: Mesh. Changes the design (one undo step). Its undo step is named like "AI: Fit Curves to Mesh Section". Needs an open design.

## What it does

Put real curves on the section lines of a sketch made by mesh_section_sketch (Fit Curves to Mesh Section): the fewest lines, arcs and circles within tolerance, joined end to end, or one circle, ellipse or closed spline for each line. The section lines become construction: the sketch is ready to extrude. Answers the curves with their radii and sizes and the largest deviation; round them to the sizes that were meant with set_sketch_dimension or by drawing again.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `sketch` | string |  |  |  | the section sketch's id (default: the newest one with a section) |
| `type` | `lines_and_arcs` \| `circle` \| `ellipse` \| `closed_spline` |  | `"lines_and_arcs"` |  | what to fit to every section line |
| `tolerance` | number or string |  |  | > 0 | how far a curve may be from the section (mm; default: a thousandth of the section's size, more on a noisy scan) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `smallest` | number or string |  | `0` |  | leave section lines smaller than this (mm across) out: specks of a scan A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: four lines and a circle on that section, ready to extrude

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [30, 20, 4]}]}},
  {"tool": "hole", "args": {"sketch": "Sketch2", "diameter": 8, "through_all": true}},
  {"tool": "export", "args": {"format": "stl", "path": "/home/me/fission180/plate.stl"}},
  {"tool": "new_design", "args": {"name": "Mesh"}},
  {"tool": "import_file", "args": {"path": "/home/me/fission180/plate.stl"}},
  {"tool": "mesh_section_sketch", "args": {"plane": "XY", "distance": 5}}
]
```

The call:

```json
{"tool": "fit_mesh_section", "args": {}}
```

The answer:

```text
Done: AI: Fit Curves to Mesh Section. Mesh Section plate now has 4 lines, 1 circle on 2 section lines, within 0.00831058 mm (tolerance 0.08 mm): line (60, 40) to (0, 40); line (0, 40) to (0, 0); line (0, 0) to (60, 0); line (60, 0) to (60, 40); circle r 3.99991 at (29.9998, 20). No solid body yet.
```

## More argument examples

- clean curves on the newest section sketch:
  `{}`
- smooth outlines:
  `{"sketch": "Sketch", "type": "closed_spline", "tolerance": 0.2}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
