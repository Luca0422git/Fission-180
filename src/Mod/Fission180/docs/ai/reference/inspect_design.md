# `inspect_design`: Inspect design

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: BROWSER + TIMELINE + Properties (everything at once). Category: Inspect and measure. Read-only. Needs nothing.

## What it does

Read the whole design as numbers, to check work before trusting a picture: every body (valid solid or not, volume mm3, area mm2, bounding box and size mm, centre of mass, number of solids, faces, edges and corners, material and mass, shown or hidden); every timeline step in order (id, name, kind, body, done or rolled back, suppressed, status and the error message when it failed, its main values; detail full adds every option as get_step shows them); user parameters; components and joints; construction geometry; sketches (closed areas, fully constrained); drawings; and what is selected in Fission 180 (window only). The answer has a snapshot id: diff_design since it shows what changed later. bodies: only these (step ids). The summary leaves out what is as usual (a body of one valid, closed solid, shown; a step that is done and ok; a name or kind its id says) and what physical_properties tells (area, centre of mass); a big design answers its first 30 bodies and 60 steps, and says how to get the others.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `detail` | `summary` \| `full` |  | `"summary"` |  | full adds every step's definition |
| `bodies` | array of strings |  |  | at least 1 item(s) | only these bodies (default: all) |
| `snapshot` | boolean |  | `true` |  | false: keep no snapshot (the resource fission180://design reads this way, so reading it does not push out the snapshot ids you hold) |

## Answer

A plain sentence, then JSON with: `design`, `id`, `file`, `units`, `active_body`, `bodies`, `timeline`, `history_marker`, `parameters`, `sketches`, `workspace`, `selection`, `summary`, `snapshot`. The example below shows a real one.

## Errors

- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: everything at once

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
{"tool": "inspect_design", "args": {}}
```

The answer:

```text
Example: 1 body, 4 steps. Snapshot S1.
{"design":"Example",
"id":"Example",
"file":null,
"units":"mm, mm2, mm3, g, degrees",
"active_body":"Body",
"bodies":[
{"id":"Body","label":"Body1","solids":1,"faces":7,"edges":14,"solid":true,"volume_mm3":23497.3452,"area_mm2":6950.7964,"bbox_mm":{"min":[0,0,0],"max":[60,40,10],"size":[60,40,10]},"valid":true,"center_of_mass_mm":[30,20,5],"tip":"Hole1","material":"Steel (default)","mass_g":185.629}],
"timeline":[
{"id":"Sketch1","name":"Sketch 1","kind":"sketch","body":"Body","values":{"base.width":60,"base.height":40,"base.x":0,"base.y":0}},
{"id":"Extrude1","name":"Extrude 1","kind":"extrude","body":"Body","values":{"Distance":10,"Taper":0},"where":"x 0 to 60, y 0 to 40, z 0 to 10"},
{"id":"Sketch2","name":"Sketch 2","kind":"sketch","body":"Body","values":{"g0.diameter":8,"g0.x":30,"g0.y":20},"where":"fixed 10 mm off XY (edit_step offset moves it)"},
{"id":"Hole1","name":"Hole 1","kind":"hole","body":"Body","values":{"Diameter":8},"where":"8 across at x 30, y 20, z 0 to 10"}],
"history_marker":{"after_step":"Hole1","slot":4,"at_end":true},
"parameters":[],
"sketches":[{"id":"Sketch1","label":"Sketch1","curves":4,"closed_areas":1,"fully_constrained":true},{"id":"Sketch2","label":"Sketch2","curves":1,"closed_areas":1,"fully_constrained":true}],
"workspace":null,
"selection":[],
"summary":{"bodies":1,"solid_bodies":1,"steps":4,"failed_steps":[],"invalid_bodies":[],"total_volume_mm3":23497.3452},
"snapshot":"S1"}
```

## More argument examples

- everything about the open design, with a snapshot id:
  `{}`
- also every step's options:
  `{"detail": "full"}`

## See also

- Recipe: [L bracket with mounting holes](fission180://docs/recipes/bracket.md)
- Recipe: [enclosure with a lid](fission180://docs/recipes/enclosure-with-lid.md)
- Recipe: [flange with a bolt circle](fission180://docs/recipes/flange-bolt-pattern.md)
- Recipe: [a pair of meshing spur gears](fission180://docs/recipes/gear-pair.md)
- Recipe: [lofted handle](fission180://docs/recipes/lofted-handle.md)
- Recipe: [parametric mounting plate](fission180://docs/recipes/parametric-plate.md)
- Recipe: [sheet-like U bracket (thin extrude with bends)](fission180://docs/recipes/sheet-like-part.md)
- Recipe: [cantilever snap-fit hook](fission180://docs/recipes/snap-fit.md)
- Recipe: [curved panel from a surface patch](fission180://docs/recipes/surface-patch.md)
- Recipe: [threaded fastener (hex bolt M8 x 30)](fission180://docs/recipes/threaded-fastener.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
