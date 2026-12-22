# `move_copy`: Move / copy

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > MODIFY > Move/Copy (M). Category: Modify. Changes the design (one undo step). Its undo step is named like "AI: Move". Needs an open design.
It builds the design step(s) `move_bodies`, `move_face`, `component_move` (the golden models' step language).

## What it does

Fusion's Move/Copy. What moves: bodies (step ids), faces (a selector: the faces move, the body follows) or components (component ids). move_type free (dx dy dz and rotations rx ry rz about pivot), translate (dx, dy, dz), rotate (angle about axis X / Y / Z through pivot), point_to_point (from_point to to_point), point_to_position (from_point goes to px, py, pz). copy: move a copy (bodies). capture (components): record the move as a timeline step (Capture Position). A Move of bodies is a step at its place in the timeline, as in Fusion: steps added to a body after it are not moved or copied with it. Its values are model parameters (X Distance, Y Distance, Z Distance, X/Y/Z Angle, Angle, Distance...): set_model_parameter gives them a formula, and edit_step takes a formula as a text (set {"dx": "gap * 2"}) or other bodies (set {"bodies": [...]}). All lengths are in millimetres (mm) and all angles in degrees. A length may also be given as a text with its unit, as a person types it ("1 1/2 in", "3/4 in", "38 mm"); a text without a unit is in the design's units (get_design: design_units).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `bodies` | array of strings |  |  | at least 1 item(s) | the bodies |
| `faces` | object |  |  |  | the faces (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `more_faces` | array of objects |  |  |  | with faces: faces of other bodies that move with them |
| `components` | array of strings |  |  | at least 1 item(s) | the components |
| `move_type` | `free` \| `translate` \| `rotate` \| `point_to_point` \| `point_to_position` |  |  |  |  |
| `dx` | number or string |  | `0` |  | (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `dy` | number or string |  | `0` |  | (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `dz` | number or string |  | `0` |  | (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `rx` | number | deg | `0` |  | (degrees) |
| `ry` | number | deg | `0` |  | (degrees) |
| `rz` | number | deg | `0` |  | (degrees) |
| `angle` | number | deg |  |  | rotate (degrees) |
| `axis` | `X` \| `Y` \| `Z` |  |  |  | rotate: an origin axis |
| `pivot` | array of 3 numbers |  |  |  | the point rotations turn about |
| `from_point` | array of 3 numbers | mm |  |  | [x, y, z] in design coordinates (mm) |
| `to_point` | array of 3 numbers | mm |  |  | [x, y, z] in design coordinates (mm) |
| `px` | number or string |  |  |  | (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `py` | number or string |  |  |  | (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `pz` | number or string |  |  |  | (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `copy` | boolean |  | `false` |  |  |
| `capture` | boolean |  | `false` |  | components: a Move step in the timeline |
| `name` | string |  |  |  | a descriptive name for the new body (several: numbered), e.g. "Base plate" (required in effect: unnamed bodies and sketches must be renamed before the next change) |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: give exactly one of bodies, faces, components (what is moved).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.

## Example 1: move the box 30 mm along X

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": 40, "y": 10, "length": 40, "width": 20, "height": 20, "operation": "new_body"}}
]
```

The call:

```json
{"tool": "move_copy", "args": {"bodies": ["Primitive1"], "move_type": "translate", "dx": 30}}
```

The answer:

```text
Done: AI: Move. Its id is 'Move'. Bodies now: Body1: 24000 mm3, 60 x 40 x 10 mm from (0, 0, 0); Body2: 16000 mm3, 40 x 20 x 20 mm from (70, 10, 0).
```

## More argument examples

- move a body 30 mm along X:
  `{"bodies": ["Extrude2"], "move_type": "translate", "dx": 30}`
- push the +X face out 5 mm:
  `{"faces": {"normal": [1, 0, 0], "count": 1}, "dx": 5}`

## See also

- Recipe: [a pair of meshing spur gears](fission180://docs/recipes/gear-pair.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `bodies_move_copy`, `bodies_move_edit`, `bodies_move_free`, `bodies_move_point_to_point`, `bodies_move_point_to_position`, `bodies_move_rotate_pivot`, `bodies_move_rotate_z`, `bodies_move_then_cut`, `bodies_move_translate`, `bodies_move_two_bodies`, `direct_align_split_onto_plane`, `mirror_body_new_body_move_after` and 15 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
