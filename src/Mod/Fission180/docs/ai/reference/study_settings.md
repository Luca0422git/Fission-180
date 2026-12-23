# `study_settings`: Study settings

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP > MANAGE > Settings. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Study settings". Needs an open design.

## What it does

Read or change a study's settings; with none given it answers them all. mesh_size: average element size in % of the model's size (default 10, Fusion's; smaller is finer and slower), or mesh_size_mm as a length; element_order parabolic (default, more accurate) or linear; curved_elements; gravity on / off (off by default) and gravity_direction; remove_rigid_body_modes: for a model held by nothing whose loads balance (off by default); contact_tolerance: bodies closer than this (mm, default 0.1) touch; contact_type: the contact touching bodies get (Fusion's automatic contacts: bonded = glued, the default; separation = may open and slide; sliding = slides, never opens; rough = may open, never slides; no_contact = no force between them; offset_bonded = glued, and bodies with a gap up to offset_search glued across it); offset_search: Offset Bonded's search distance (mm, default 1); contacts: a type for one pair ([{bodies: [a, b], type, friction}], Fusion's Contact Manager; automatic = back to contact_type; friction for separation only; offset_bonded also for two bodies with a gap within offset_search); thin_walls: elements at most twice a thin wall's thickness (on); safety_basis yield / ultimate for every body (set_study_material sets one body's; per_body = they differ); keep_results: keep the mesh and results in the design file (on; off keeps only the numbers, the file stays small); adaptive_refinement (Fusion's Adaptive Mesh Refinement, none by default): solve, refine where the stress changes the most, solve again until the peak von Mises stress changes by less than 10 / 5 / 2 % (low / medium / high; a modal study watches its lowest frequency, a thermal one its range of temperatures; not for buckling or heat over time). modes: how many modes a modal (8) or buckling (3) study finds; preload: a modal study pulled or pressed by its loads vibrates faster or slower (off); frequency_range [lowest, highest] Hz of a modal study (0: no limit); stress_free_temperature (°C, 25): where a thermal_stress study has no stress; heat_over_time: a thermal study finds how the temperatures change from the start on instead of where they end up (it then needs no way out for the heat; tens of seconds to minutes to solve); shake: a modal study also answers how far the held part swings, and its stress, at one frequency (a motor's turns a minute / 60). shape: a shape_optimization study's criteria (it has no mesh or contacts of its own). study: the study's id or name (create_study answers it; default the newest study).

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `mesh_size` | number or string |  |  | >= 0.5, <= 50 | average element size, % of the model size |
| `mesh_size_mm` | number or string |  |  | >= 0 | average element size in mm (0: use mesh_size) |
| `element_order` | `parabolic` \| `linear` |  |  |  | element order |
| `curved_elements` | boolean |  |  |  | parabolic elements follow curved faces |
| `simplify` | array of objects |  |  |  | SIMPLIFY: what this study does without (the design keeps it): [{"step": id}, {"face": selector, "of": body}]; [] = nothing |
| `replace_with_primitives` | array of objects |  |  |  | SIMPLIFY > Replace with Primitives: a plain solid stands for bodies in this study (all its replacements; [] = none) |
| `gravity` | boolean |  |  |  | switch gravity on or off |
| `gravity_direction` | array of 3 numbers |  |  |  | which way gravity pulls [x, y, z] |
| `remove_rigid_body_modes` | boolean |  |  |  | hold free pieces whose loads balance |
| `contact_tolerance` | number or string |  |  | >= 0, <= 10 | bodies closer than this touch (mm) |
| `contact_type` | `bonded` \| `separation` \| `sliding` \| `rough` \| `no_contact` \| `offset_bonded` |  |  |  | the contact touching bodies get |
| `offset_search` | number or string |  |  | >= 0, <= 100 | Offset Bonded's search distance: bodies with a gap up to this are glued across it (mm) |
| `contacts` | array of objects |  |  |  | a contact type for a pair of bodies (Contact Manager) |
| `thin_walls` | boolean |  |  |  | elements at most twice a thin wall's thickness |
| `safety_basis` | `yield` \| `ultimate` |  |  |  | what the safety factor divides |
| `keep_results` | boolean |  |  |  | keep the mesh and results in the design file |
| `adaptive_refinement` | `none` \| `low` \| `medium` \| `high` |  |  |  | solve again on a mesh made finer where the stress changes the most, until the peak stress settles (low 2, medium 4, high 6 solves at most) |
| `modes` | integer |  |  | >= 1, <= 100 | modal / buckling: how many modes to find |
| `preload` | boolean |  |  |  | modal: with the stress of its loads |
| `frequency_range` | array of 2 numbers |  |  |  | modal: only modes between these (Hz; 0: no limit) |
| `stress_free_temperature` | number |  |  |  | thermal_stress: °C at which it has no stress |
| `shake` | object or boolean |  |  |  | modal: the steady swinging at a frequency, with what is given of these; true / false: on / off |
| `shape` | object |  |  |  | shape_optimization: what the new shape shall be, with what is given of these |
| `shape.goal` | `stiff` \| `light` |  |  |  | stiff: the stiffest part at the weight (default); light: the lightest that still has `safety` |
| `shape.percent` | number |  |  | >= 1, <= 100 | stiff: the weight that stays, % of the part's (30) |
| `shape.mass_g` | number |  |  | > 0 | stiff: the weight wanted in grams, instead of percent |
| `shape.safety` | number |  |  | > 0 | the safety factor the check must reach (2) |
| `shape.movement` | number or string |  |  | >= 0 | light: the most a loaded place may move, mm (0: no limit) |
| `shape.thinnest` | number or string |  |  | >= 0 | no rib or wall thinner than this, mm (0: as thin as the cubes allow) |
| `shape.mirror` | array of strings |  |  | at least 0 item(s), at most 3 item(s) | same on both sides of the middle, across these axes |
| `shape.detail` | `coarse` \| `medium` \| `fine` |  |  |  | how fine it is worked out (medium); finer is slower |
| `shape.cube` | number or string |  |  | >= 0 | instead of detail: the size of the cubes it is worked out on, mm (0: from detail) |
| `shape.make` | `any` \| `print` \| `mill` \| `cut` |  |  |  | how it will be made: any (default), print (no supports), mill (the cutter reaches all of it from `ways`), cut (the same all through, along `along`) |
| `shape.up` | `+x` \| `-x` \| `+y` \| `-y` \| `+z` \| `-z` |  |  |  | print: which side is up (+z) |
| `shape.overhang` | number | deg |  | >= 0, <= 89 | print: the flattest underside without support, degrees from the plate (45) |
| `shape.ways` | array of strings |  |  | at least 1 item(s), at most 6 item(s) | mill: the sides the cutter comes from |
| `shape.tool` | number or string |  |  | >= 0 | mill: the cutter's diameter, mm |
| `shape.along` | `x` \| `y` \| `z` |  |  |  | cut: the axis it is cut along (z) |
| `shape.keep_loaded` | boolean |  |  |  | the held and loaded faces stay (true) |
| `shape.depth` | number or string |  |  | >= 0 | how deep under those faces the material stays, mm (0: two cubes) |
| `heat_over_time` | object or boolean |  |  |  | thermal: the temperatures over time, with what is given of these; true / false: on / off |

## Answer

A plain sentence, then JSON with: `study`, `id`, `mesh_size`, `mesh_size_mm`, `element_order`, `curved_elements`, `gravity`, `gravity_direction`, `remove_rigid_body_modes`, `contact_tolerance`, `contact_type`, `offset_search`, `contacts`, `thin_walls`, `safety_basis`, `keep_results`, `adaptive_refinement`, `local_mesh_controls`, `simplify`, `type`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a finer mesh and gravity on

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {}}
]
```

The call:

```json
{"tool": "study_settings", "args": {"mesh_size": 5, "gravity": true}}
```

The answer:

```text
Done: Study 1 - Static Stress's settings changed.
{"study":"Study 1 - Static Stress",
"id":"SimStudy",
"mesh_size":5,
"mesh_size_mm":0,
"element_order":"parabolic",
"curved_elements":true,
"gravity":true,
"gravity_direction":[0,0,-1],
"remove_rigid_body_modes":false,
"contact_tolerance":0.1,
"contact_type":"bonded",
"offset_search":1,
"contacts":[],
"thin_walls":true,
"safety_basis":"yield",
"keep_results":true,
"adaptive_refinement":"none",
"local_mesh_controls":[],
"simplify":"nothing",
"type":"static_stress"}
```

## More argument examples

- the settings as they are:
  `{}`
- a finer mesh and gravity on:
  `{"mesh_size": 5, "gravity": true}`
- the lid may lift off the box:
  `{"contacts": [{"bodies": ["Lid", "Box"], "type": "separation"}]}`

## See also

- Recipe: [how hot does it get, and at what speed does it hum? (Thermal, Modal, Thermal Stress, Buckling)](fission180://docs/recipes/heat-and-vibration.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
