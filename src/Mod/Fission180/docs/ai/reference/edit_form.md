# `edit_form`: Edit Form

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: Timeline: double-click a Form step. Category: Form (free shapes). Changes the design (one undo step). Its undo step is named like "AI: Edit Form". Needs an open design.

## What it does

Change a form that create_form or a person made (the FORM workspace), by more edits on it; the steps after it follow. Each edit is an object with do and the rows of that tool's dialog by name; they run in order, all or none. Shapes: box, plane, cylinder (open ends), sphere, torus, quadball (sizes are the smooth body's; *_faces how many faces; plane, x, y where; symmetry mirror | circular), pipe, extrude, revolve, sweep, loft (curves), face. Shaping: move (pick + by [x, y, z] | out mm | to {z: 12}, turn [degrees x 3], scale, about, soft mm: the faces round about follow), pull_out (the same, new faces drawn out of picked faces or rim edges), reach (through: [[place on the form, place its surface shall pass], ...]: exact), brush (kind: grab | inflate | smooth | flatten | pinch along path: places on the form; size mm across, strength %, by [x, y, z] for grab, invert, times, refine: true for finer faces where it needs them). Tools: insert_edge, subdivide, bridge, fill_hole, thicken, crease, uncrease, bevel_edge, slide_edge, weld_vertices, smooth, flatten, delete, match... wrap_mesh (clay round a scan: mesh: its id; start, faces, fit + tolerance), mirror_internal, mirror_duplicate, circular_duplicate, clear_symmetry, repair_body, make_uniform, convert. get_form with about: a tool's name lists its rows. Things are picked by where they are on the smooth surface, never remembered by number (edits number them anew): pick {"faces": [[x, y, z], ...]} takes the face nearest to each place (edges, points the same); {"faces": {"box": [x0, y0, z0, x1, y1, z1], "facing": [x, y, z], "within": 45}} all there; {"edges": {"loop": [x, y, z]}} the line through the edge there, "ring" the edges beside it, "rim" the open rim there, {"around": {"facing": [0, 0, -1]}} the outline of those faces; {"bodies": [[x, y, z]]}; "all"; "last" what the edit before left picked. A tool with two boxes takes each by its name. Curves: a sketch's id, {sketch, near: [x, y, z]} for one of several, or a row of places [[x, y, z], ...]. Planes: XY, XZ, YZ, {origin, normal}, a plane's id; axes: X, Y, Z, {origin, direction}.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `form` | string |  |  |  | the form: its step's or body's id (default: the only one) |
| `edits` (required) | array of objects |  |  | at least 1 item(s), at most 200 item(s) | Each edit is an object with do and the rows of that tool's dialog by name; they run in order, all or none. Shapes: box, plane, cylinder (open ends), sphere, torus, quadball (sizes are the smooth body's; *_faces how many faces; plane, x, y where; symmetry mirror \| circular), pipe, extrude, revolve, sweep, loft (curves), face. Shaping: move (pick + by [x, y, z] \| out mm \| to {z: 12}, turn [degrees x 3], scale, about, soft mm: the faces round about follow), pull_out (the same, new faces drawn out of picked faces or rim edges), reach (through: [[place on the form, place its surface shall pass], ...]: exact), brush (kind: grab \| inflate \| smooth \| flatten \| pinch along path: places on the form; size mm across, strength %, by [x, y, z] for grab, invert, times, refine: true for finer faces where it needs them). Tools: insert_edge, subdivide, bridge, fill_hole, thicken, crease, uncrease, bevel_edge, slide_edge, weld_vertices, smooth, flatten, delete, match... wrap_mesh (clay round a scan: mesh: its id; start, faces, fit + tolerance), mirror_internal, mirror_duplicate, circular_duplicate, clear_symmetry, repair_body, make_uniform, convert. get_form with about: a tool's name lists its rows. Things are picked by where they are on the smooth surface, never remembered by number (edits number them anew): pick {"faces": [[x, y, z], ...]} takes the face nearest to each place (edges, points the same); {"faces": {"box": [x0, y0, z0, x1, y1, z1], "facing": [x, y, z], "within": 45}} all there; {"edges": {"loop": [x, y, z]}} the line through the edge there, "ring" the edges beside it, "rim" the open rim there, {"around": {"facing": [0, 0, -1]}} the outline of those faces; {"bodies": [[x, y, z]]}; "all"; "last" what the edit before left picked. A tool with two boxes takes each by its name. Curves: a sketch's id, {sketch, near: [x, y, z]} for one of several, or a row of places [[x, y, z], ...]. Planes: XY, XZ, YZ, {origin, normal}, a plane's id; axes: X, Y, Z, {origin, direction}. |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: edits is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a new limb of 10 mm drawn out of one face

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_form", "args": {"name": "Pebble", "edits": [{"do": "box", "length": 60, "width": 40, "height": 20}]}}
]
```

The call:

```json
{"tool": "edit_form", "args": {"edits": [{"do": "pull_out", "pick": {"faces": [[27, 9, 14]]}, "out": 10, "scale": 0.7}]}}
```

The answer:

```text
Done: AI: Edit Form. 1 pull_out: +4 faces; picked now: the face at (38.03, 12.01, 19.01). Pebble (body 'Body', step 'Form'): 28 faces, 68.03 x 40 x 21.11 mm, from (-30, -20, 0) to (38.03, 20, 21.11). Bodies now: Pebble: 39573.1 mm3, 68.03 x 40 x 21.12 mm from (-30, -20, 0).
```

## More argument examples

- the top raised to exactly 26 mm:
  `{"edits": [{"do": "reach", "through": [[[0, 0, 20], [0, 0, 26]]]}]}`
- a stroke of the Inflate brush over the top:
  `{"edits": [{"do": "brush", "kind": "inflate", "path": [[-10, 0, 20], [10, 0, 20]], "size": 60}]}`

## See also

- Recipe: [free shapes with a form (a mouse, a knob, a bottle with a handle, a chair shell)](fission180://docs/recipes/form-shapes.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
