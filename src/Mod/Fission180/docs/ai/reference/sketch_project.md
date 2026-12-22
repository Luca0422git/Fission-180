# `sketch_project`: Project / Include

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SKETCH > CREATE > Project / Include (Project, Intersect, Include 3D Geometry, Project to Surface, Isoparametric Curve, Intersection Curve, Spun Profile). Category: Sketch. Changes the design (one undo step). Its undo step is named like "AI: Project". Needs an open design.

## What it does

Bring model geometry into a sketch; it follows the model. project: edges / faces (their outline) / body (every edge) of body of (default: the sketch's body; another body or component works too) flattened onto the sketch (purple, they make profiles); include_3d: the same as reference curves (no profiles) kept where they are in space (what leaves the sketch plane goes into the sketch's Included Curves, 3D curves that follow the model; 3D Sketch lines snap to their points), also construction points and axes (work: their ids); a sketch edited from the timeline takes its own body as it is at the sketch (later steps do not exist there yet); intersect: where the sketch plane cuts faces / edges / body; project_to_surface: the sketch's curves (indexes) landed on faces as 3D curves (along closest | normal); isoparametric: U or V curves of one face (direction, fraction 0..1 or count spread evenly); intersection_curve: the 3D curve where curves of one sketch (curves, of from_sketch, default this one) meet curves of another sketch at an angle to it (with_sketch, with_curves) or faces, each stretched along its sketch's normal: a side view and a top view give the path for sweep or pipe; spun_profile: the outline body of sweeps when spun about axis, as closed purple curves. Answers what came in.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `sketch` (required) | string |  |  |  | the sketch |
| `kind` (required) | `project` \| `include_3d` \| `intersect` \| `project_to_surface` \| `isoparametric` \| `intersection_curve` \| `spun_profile` |  |  |  |  |
| `of` | string |  |  |  | the body the selectors look at (default: the sketch's body) |
| `edges` | object |  |  |  | model edges (an edge selector: filters type, parallel, radius, on_faces, not_on_faces, at, all, count, any_of; see get_help topic selectors). Give count. |
| `faces` | object |  |  |  | model faces (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `body` | boolean |  | `false` |  | every edge of the body |
| `work` | array of strings |  |  | at least 1 item(s) | include_3d: ids of construction points or axes (the origin's too: X_Axis, Y_Axis, Z_Axis, Origin), included whole |
| `linked` | boolean |  | `true` |  | project: false copies the edges in as the sketch's own curves, exactly, that do not follow the model (Fusion's Projection Link off) |
| `curves` | array of integers |  |  | at least 1 item(s) | project_to_surface, intersection_curve: sketch curve indexes |
| `from_sketch` | string |  |  |  | intersection_curve: the sketch curves are in (default: sketch) |
| `with_sketch` | string |  |  |  | intersection_curve: the other sketch |
| `with_curves` | array of integers |  |  | at least 1 item(s) | intersection_curve: curve indexes of with_sketch |
| `axis` | string |  |  |  | spun_profile: H or V (the sketch's own horizontal or vertical axis), or the id of a construction or origin axis |
| `tolerance` | number or string |  |  | >= 0.001, <= 10 | spun_profile: how far the outline may lie from the body, mm (default 0.01) |
| `flip` | boolean |  | `false` |  | spun_profile: the other side of the axis |
| `along` | `closest` \| `normal` |  | `"closest"` |  | project_to_surface |
| `direction` | `U` \| `V` |  | `"U"` |  | isoparametric |
| `fraction` | number | 0..1 |  | >= 0, <= 1 | isoparametric: 0..1 across the face |
| `count` | integer | count |  | >= 1, <= 50 | isoparametric: curves spread evenly |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: sketch is missing; kind is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the plate's top outline into the sketch above it

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_curve_sketch", "args": {"plane": "XY", "offset": 20, "curves": [{"point": [0, 0]}]}}
]
```

The call:

```json
{"tool": "sketch_project", "args": {"sketch": "Sketch2", "kind": "project", "faces": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}}}
```

The answer:

```text
Done: AI: Project: 4 curves into Sketch2. The body's size and place are as before.
```

## Example 2: the bent wire whose side view and top view are drawn

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_curve_sketch", "args": {"plane": "XZ", "curves": [{"line": [0, 0, 20, 10]}]}},
  {"tool": "create_curve_sketch", "args": {"plane": "XY", "curves": [{"line": [0, 0, 20, 20]}]}},
  {"tool": "create_curve_sketch", "args": {"plane": "YZ", "curves": [{"point": [0, 0]}]}}
]
```

The call:

```json
{"tool": "sketch_project", "args": {"sketch": "Sketch3", "kind": "intersection_curve", "from_sketch": "Sketch1", "curves": [0], "with_sketch": "Sketch2", "with_curves": [0]}}
```

The answer:

```text
Done: AI: Intersection Curve: 1 3D curve where they meet into Sketch3 (id 'IntersectionCurves'). No solid body yet.
```

## More argument examples

- the top face's outline into Sketch2, to extrude from it:
  `{"sketch": "Sketch2", "kind": "project", "faces": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
