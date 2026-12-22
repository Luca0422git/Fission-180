# `circular_pattern`: Circular pattern

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CREATE > Pattern > Circular Pattern. Category: Create (SOLID). Changes the design (one undo step). Its undo step is named like "AI: Circular pattern". Needs a solid body.
It builds the design step(s) `circular_pattern` (the golden models' step language).

## What it does

Fusion's Circular Pattern dialog: repeat features, faces or the whole body around an axis: X | Y | Z, {"edge": selector} (a straight edge) or {"face": selector} (a round face's axis). quantity; type full (360 degrees; the default without an angle) | angle (the total angle) | symmetric. (rules: [expressions](fission180://docs/tools.md#help-expressions))

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `features` | array of strings |  |  | at least 1 item(s) | Pattern Type Features: the steps to repeat |
| `faces` | object |  |  |  | Pattern Type Faces: the faces to repeat (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `body` | boolean |  |  |  | Pattern Type Bodies: the whole body (copies: new bodies) |
| `bodies` | array of strings |  |  | at least 1 item(s) | Pattern Type Bodies of several bodies at once: a step id in each body (one step, every body copied; Mirror join: each body joined with its own mirror image) |
| `expressions` | object |  |  |  | {field: formula}: a parameter or formula typed in a field (it keeps driving it) |
| `suppressed` | array of integers |  |  |  | Suppression: numbers of the copies left out |
| `compute` | `optimized` \| `identical` \| `adjust` |  |  |  | Compute Option |
| `axis` (required) | string or object |  |  |  | X, Y, Z or a pick |
| `quantity` | integer | count | `3` | >= 1 |  |
| `type` | `full` \| `angle` \| `symmetric` |  | `"full"` |  |  |
| `angle` | number | deg |  |  | total angle (degrees) |
| `name` | string |  |  |  | a descriptive name for the new body (several: numbered; no new body: the step): an unnamed body or sketch must be renamed before the next change |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Without a solid body: `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Called without arguments, the arguments are refused before anything runs: `Not done: axis is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.

## Example 1: four bosses around the Z axis

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [10, 20, 5]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch2", "distance": 5}}
]
```

The call:

```json
{"tool": "circular_pattern", "args": {"features": ["Extrude2"], "axis": "Z", "quantity": 4}}
```

The answer:

```text
Done: AI: Circular pattern. Its id is 'Pattern1'. Bodies now: Body1: 25570.8 mm3, 85 x 65 x 15 mm from (-25, -25, 0).
```

## More argument examples

- eight holes around a round face's axis:
  `{"features": ["Hole1"], "axis": {"face": {"type": "cylinder", "radius": 20, "count": 1}}, "quantity": 8}`

## See also

- Recipe: [flange with a bolt circle](fission180://docs/recipes/flange-bolt-pattern.md)
- Recipe: [a jar with a screw lid (3D printed threads with clearance)](fission180://docs/recipes/jar-with-screw-lid.md)
- Recipe: [revolved knob with grip grooves](fission180://docs/recipes/revolved-knob.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `deep_edit_flange`, `pattern_adjust_revolve_to_plane`, `pattern_circ_after_primitive_off_origin`, `pattern_circ_faces_bolt_circle`, `pattern_circ_suppressed_bodies`, `pattern_circ_symmetric_holes`
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
