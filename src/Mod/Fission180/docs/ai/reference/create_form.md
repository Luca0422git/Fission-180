# `create_form`: Create Form

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CREATE > Create Form. Category: Form (free shapes). Changes the design (one undo step). Its undo step is named like "AI: Create Form". Needs nothing.

## What it does

Make a free, smooth shape (Create Form, a T-spline-like body): a mouse, a handle, a bottle, a seat, anything that is pushed and pulled rather than drawn. A closed form becomes a solid, an open one a surface body; fillet, shell, holes, combine work on it as on any body, and edit_form changes it later. For flat, round and straight parts take sketches and extrude: they are exact and quicker. Start with few faces. Each edit is an object with do and the rows of that tool's dialog by name; they run in order, all or none. Shapes: box, plane, cylinder (open ends), sphere, torus, quadball (sizes are the smooth body's; *_faces how many faces; plane, x, y where; symmetry mirror | circular), pipe, extrude, revolve, sweep, loft (curves), face. Shaping: move (pick + by [x, y, z] | out mm | to {z: 12}, turn [degrees x 3], scale, about, soft mm: the faces round about follow), pull_out (the same, new faces drawn out of picked faces or rim edges), reach (through: [[place on the form, place its surface shall pass], ...]: exact), brush (kind: grab | inflate | smooth | flatten | pinch along path: places on the form; size mm across, strength %, by [x, y, z] for grab, invert, times, refine: true for finer faces where it needs them). Tools: insert_edge, subdivide, bridge, fill_hole, thicken, crease, uncrease, bevel_edge, slide_edge, weld_vertices, smooth, flatten, delete, match... wrap_mesh (clay round a scan: mesh: its id; start, faces, fit + tolerance), mirror_internal, mirror_duplicate, circular_duplicate, clear_symmetry, repair_body, make_uniform, convert. get_form with about: a tool's name lists its rows. Things are picked by where they are on the smooth surface, never remembered by number (edits number them anew): pick {"faces": [[x, y, z], ...]} takes the face nearest to each place (edges, points the same); {"faces": {"box": [x0, y0, z0, x1, y1, z1], "facing": [x, y, z], "within": 45}} all there; {"edges": {"loop": [x, y, z]}} the line through the edge there, "ring" the edges beside it, "rim" the open rim there, {"around": {"facing": [0, 0, -1]}} the outline of those faces; {"bodies": [[x, y, z]]}; "all"; "last" what the edit before left picked. A tool with two boxes takes each by its name. Curves: a sketch's id, {sketch, near: [x, y, z]} for one of several, or a row of places [[x, y, z], ...]. Planes: XY, XZ, YZ, {origin, normal}, a plane's id; axes: X, Y, Z, {origin, direction}.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `edits` (required) | array of objects |  |  | at least 1 item(s), at most 200 item(s) | Each edit is an object with do and the rows of that tool's dialog by name; they run in order, all or none. Shapes: box, plane, cylinder (open ends), sphere, torus, quadball (sizes are the smooth body's; *_faces how many faces; plane, x, y where; symmetry mirror \| circular), pipe, extrude, revolve, sweep, loft (curves), face. Shaping: move (pick + by [x, y, z] \| out mm \| to {z: 12}, turn [degrees x 3], scale, about, soft mm: the faces round about follow), pull_out (the same, new faces drawn out of picked faces or rim edges), reach (through: [[place on the form, place its surface shall pass], ...]: exact), brush (kind: grab \| inflate \| smooth \| flatten \| pinch along path: places on the form; size mm across, strength %, by [x, y, z] for grab, invert, times, refine: true for finer faces where it needs them). Tools: insert_edge, subdivide, bridge, fill_hole, thicken, crease, uncrease, bevel_edge, slide_edge, weld_vertices, smooth, flatten, delete, match... wrap_mesh (clay round a scan: mesh: its id; start, faces, fit + tolerance), mirror_internal, mirror_duplicate, circular_duplicate, clear_symmetry, repair_body, make_uniform, convert. get_form with about: a tool's name lists its rows. Things are picked by where they are on the smooth surface, never remembered by number (edits number them anew): pick {"faces": [[x, y, z], ...]} takes the face nearest to each place (edges, points the same); {"faces": {"box": [x0, y0, z0, x1, y1, z1], "facing": [x, y, z], "within": 45}} all there; {"edges": {"loop": [x, y, z]}} the line through the edge there, "ring" the edges beside it, "rim" the open rim there, {"around": {"facing": [0, 0, -1]}} the outline of those faces; {"bodies": [[x, y, z]]}; "all"; "last" what the edit before left picked. A tool with two boxes takes each by its name. Curves: a sketch's id, {sketch, near: [x, y, z]} for one of several, or a row of places [[x, y, z], ...]. Planes: XY, XZ, YZ, {origin, normal}, a plane's id; axes: X, Y, Z, {origin, direction}. |
| `name` | string |  |  |  | the new body's name |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: edits is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a rounded box of 60 x 40 x 20, its top raised to exactly 24 mm

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "create_form", "args": {"name": "Pebble", "edits": [{"do": "box", "length": 60, "width": 40, "height": 20}, {"do": "reach", "through": [[[0, 0, 20], [5, 0, 24]]]}]}}
```

The answer:

```text
Done: AI: Create Form. 1 box: +24 faces; picked now: 24 faces from (-28.77, -19.18, 0.41) to (28.77, 19.18, 19.59). 2 reach: picked now: the point at (5, 0, 24). Pebble (body 'Body', step 'Form'): 24 faces, 60 x 40 x 24 mm, from (-30, -20, 0) to (30, 20, 24). Bodies now: Pebble: 41482.4 mm3, 60 x 40 x 24 mm from (-30, -20, 0).
```

## More argument examples

- a rounded box, one end drawn out:
  `{"name": "Pebble", "edits": [{"do": "box", "length": 60, "width": 40, "height": 20}, {"do": "move", "pick": {"points": [[30, 0, 10]]}, "out": 10}]}`
- a mouse, the same on both sides, its front lower:
  `{"name": "Mouse", "edits": [{"do": "box", "length": 110, "width": 62, "height": 36, "length_faces": 4, "width_faces": 4, "symmetry": "mirror", "length_symmetry": false, "width_symmetry": true}, {"do": "move", "pick": {"points": {"box": [20, -40, 20, 60, 40, 40]}}, "by": [0, 0, -12]}, {"do": "crease", "pick": {"edges": {"loop": [0, 0, 0]}}}]}`

## See also

- Recipe: [a free-form object from one sentence (a knife handle for a tang, a hollow mouse in two halves, a bicycle saddle)](fission180://docs/recipes/form-objects.md)
- Recipe: [free shapes with a form (a mouse, a knob, a bottle with a handle, a chair shell)](fission180://docs/recipes/form-shapes.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
