# `edit_step`: Edit step

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: TIMELINE > double-click a step > change its fields > OK. Category: Timeline (history). Changes the design (one undo step). Its undo step is named like "AI: Edit Extrude1". Needs an open design.
It builds the design step(s) `edit`, `sf_revolve_edit`, `pattern_edit`, `sf_shell_edit`, `sf_draft_edit`, `sf_draft2_edit`, `sf_scale_edit`, `sf_scale_sketch_edit`, `body_tool_edit`, `blend_edit`, `sf_primitive_edit`, `sf_sweep_edit`, `sf_loft_edit`, `sf_rib_edit`, `sf_surface_edit`, `modify_edit`, `move_face_edit`, `sf_gear_edit`, `sf_hardware_edit`, `sf_flange_edit`, `sf_sm_more_edit`, `sf_snap_fit_edit`, `sf_lip_edit`, `sf_surface_modify_edit` (the golden models' step language).

## What it does

Change an existing step's options, as double-clicking it in the timeline: set {option: value} with the names get_step shows (extrude: distance, distance2, taper, direction, operation, through_all...; revolve: angle, type, direction, operation; fillet / chamfer: radius, distance...; hole: diameter, depth, extent, hole_type...; patterns: quantity, distance, angle...; shell, draft, scale, sweep, loft, rib, primitives, coil, pipe, gear, hardware, emboss, thread, surface, combine, split, move, align, construction planes...; sheet metal flange: height, angle, distance, position, datum, width_type...; bend, hem, corner closure, lofted flange, snap fit, lip, surface modify: the options get_step lists; flat pattern: face (a selector); joint: limits {angle: {min, max, rest}, slide: {...}}, offset, angle, flip). A fillet or chamfer also takes add_edges / add_faces (more edges); a sketch takes plane (XY, XZ, YZ, a construction plane's id or "Extrude1.Face6"), offset (mm off it, or a formula). The steps after it update and keep their faces and edges; steps that break are named in the answer. An option name the step does not have is refused with the names it has (get_step's values spellings, like Radius, are taken too; a shell takes thickness); an edit that changes nothing says so and adds no Undo step. A value may be a parameter or a formula. An extrude keeps the side it goes to; its flip means what it does in extrude: true goes against the sketch's plus side, false along it (the answer says which way it goes now).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `step` (required) | string |  |  |  | the step to change |
| `keep_through` | boolean |  | `false` |  | holes and cuts that went through still do |
| `also` | array of strings |  |  |  | more steps of its kind that get the same set |
| `set` | object |  |  |  | {option: value} |
| `add_edges` | object |  |  |  | fillet / chamfer: more edges (an edge selector: filters type, parallel, radius, on_faces, not_on_faces, at, all, count, any_of; see get_help topic selectors). Give count. |
| `add_faces` | object |  |  |  | fillet / chamfer: every edge around more faces (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: step is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.
- A size that does not fit (a radius, distance, thickness or angle in `set`) is refused, never built smaller in its place: the reason ends with the largest value that fits, found by trying smaller ones (`Largest radius that fits here: 19.99 mm (30 mm does not; ... give radius 19.99 or less).`; `Furthest ... that fits here` for a value below 0). When not even the smallest value fits, the reason says that instead (`No smaller radius fits either: Fission 180 tried down to 0.01 mm.`). A value given as a formula is not searched. See [troubleshooting](fission180://docs/troubleshooting.md#a-size-that-does-not-fit).

## Example 1: make the plate 15 mm thick (the hole follows)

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
{"tool": "edit_step", "args": {"step": "Extrude1", "set": {"distance": 15}}}
```

The answer:

```text
Done: AI: Edit Extrude1. Changed: Distance 10 mm -> 15 mm. Bodies now: Body1: 35497.3 mm3, 60 x 40 x 15 mm from (0, 0, 0). Look: Hole1 went through the part and now stops inside it. To keep it through: edit_step with through_all true (a hole: extent all).
```

## More argument examples

- make the extrude 15 mm:
  `{"step": "Extrude1", "set": {"distance": 15}}`
- change the fillet to 2 mm:
  `{"step": "Fillet1", "set": {"radius": 2}}`

## See also

- Golden models built with its steps (read one with docs_read golden/<id>): `blend_fillet_edit_radius`, `bodies_combine_follows_tool`, `book_thread_face_offset`, `boundary_fill_box_one_cell`, `comp_paste_instance_follows`, `comp_paste_new_independent`, `deep_edit_flange`, `deep_edit_motor_bracket`, `deep_edit_pi5_case`, `edit_extrude_then_shell`, `edit_fillet_radius`, `edit_pattern_count` and 88 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
