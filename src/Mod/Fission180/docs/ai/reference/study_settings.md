# `study_settings`: Study settings

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP > MANAGE > Settings. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Study settings". Needs an open design.

## What it does

Read or change a study's settings; with none given it answers them all. mesh_size: average element size in % of the model's size (default 10, Fusion's; smaller is finer and slower), or mesh_size_mm as a length; element_order parabolic (default, more accurate) or linear; curved_elements; gravity on / off (off by default) and gravity_direction; remove_rigid_body_modes: for a model held by nothing whose loads balance (off by default); contact_tolerance: bodies closer than this (mm, default 0.1) touch; contact_type: the contact touching bodies get (not in event studies; Fusion's automatic contacts: bonded = glued, the default; separation = may open and slide; sliding = slides, never opens; rough = may open, never slides; no_contact = no force between them; offset_bonded = glued, and bodies with a gap up to offset_search glued across it); offset_search: Offset Bonded's search distance (mm, default 1); contacts: a type for one pair ([{bodies: [a, b], type, friction}], Fusion's Contact Manager; automatic = back to contact_type; friction for separation only; offset_bonded also for two bodies with a gap within offset_search); thin_walls: elements at most twice a thin wall's thickness (on); safety_basis yield / ultimate for every body (set_study_material sets one body's; per_body = they differ); keep_results: keep the mesh and results in the design file (on; off keeps only the numbers, the file stays small); adaptive_refinement (Fusion's Adaptive Mesh Refinement, none by default): solve, refine where the stress changes the most, solve again until the peak von Mises stress changes by less than 10 / 5 / 2 % (low / medium / high; a modal study watches its lowest frequency, a thermal one its range of temperatures; not for buckling or heat over time). modes: how many modes a modal (8) or buckling (3) study finds; preload: a modal study pulled or pressed by its loads vibrates faster or slower (off); frequency_range [lowest, highest] Hz of a modal study (0: no limit); stress_free_temperature (°C, 25): where a thermal_stress study has no stress; heat_over_time: a thermal study finds how the temperatures change from the start on instead of where they end up (it then needs no way out for the heat; tens of seconds to minutes to solve); shake: a modal study also answers how far the held part swings, and its stress, at one frequency (a motor's turns a minute / 60); shape: a shape_optimization study's criteria (it has no mesh or contacts of its own). airflow: an electronics_cooling study's room and grid (it has no mesh, gravity or contacts of its own). molding: an injection_molding study's Process Settings; steps: a nonlinear_static study keeps its results at this many even moments (10; each is a part of the load, the solver takes smaller steps where it needs them); load_curve: how its loads come on over them: ramp (default), unload (on by half way, then off: what stays bent?) or a table [[time 0 to 1, share], ...] (below 0 pushes the other way); gravity follows it too. In a study of type quasi_static or event every two bodies can meet, slide and part, touching or not at the start: nothing has to be set. friction (0.1) is for all of them; contacts changes one pair: separation with a friction of its own, bonded (only bodies that touch at the start) or no_contact (they pass through each other). step_intervals: results a quasi_static study keeps per step (10). event_duration: how long an event is followed, in s (0.001): the time to solve grows with it, so only the hit, never the fall before it; study_results says when parts still touch at its end (then double it). event_intervals: results kept in it (20). event_damping [alpha 1/s, beta s], Rayleigh damping ([0, 0]: none, the default).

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
| `airflow` | object |  |  |  | electronics_cooling: the air around the case, what is given of room (°C, 25), natural (warm air rises: true), down ([0, 0, -1]), stands (table: its lowest side gets no air \| free: air all around), radiation (true), altitude (m, 0), grid (fast \| normal \| fine: how fine it calculates, normal) |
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
| `steps` | integer |  |  | >= 1, <= 100 | nonlinear_static: at how many even moments the results are kept |
| `load_curve` | string or array |  |  |  | nonlinear_static: ramp, unload or [[time 0..1, share of the load], ...] |
| `friction` | number |  |  | >= 0, <= 10 | event studies: of all bodies that meet |
| `step_intervals` | integer |  |  | >= 1, <= 100 | quasi_static: results kept in every step |
| `event_duration` | number |  |  | >= 1e-06, <= 10 | event: how long it is followed (s) |
| `event_intervals` | integer |  |  | >= 1, <= 100 | event: results kept in it |
| `event_damping` | array of 2 numbers |  |  |  | event: Rayleigh damping [alpha 1/s, beta s]; [0, 0]: none |
| `shake` | object or boolean |  |  |  | modal: the steady swinging at a frequency, with what is given of these; true / false: on / off |
| `shape` | object |  |  |  | shape_optimization, any of: goal stiff (default) or light (the lightest that passes); percent that stays (30) or mass_g; what the check must show: safety (2, 15 at most), movement mm; thinnest rib mm; mirror [x, y, z]; detail coarse, medium, fine or cube mm; make any, print (up +z, overhang 45), mill (ways [+z, -z], tool mm), cut (along z); keep_loaded (true), depth mm |
| `molding` | object |  |  |  | injection_molding: injection_time s, melt_temperature and mold_temperature °C (0: automatic), max_pressure MPa of the machine (180), opening auto \| x \| y \| z |
| `heat_over_time` | object or boolean |  |  |  | thermal: the temperatures over time, with what is given of these; true / false: on / off |

## Answer

A plain sentence, then JSON with: `study`, `id`, `mesh_size`, `mesh_size_mm`, `element_order`, `curved_elements`, `gravity`, `gravity_direction`, `remove_rigid_body_modes`, `contact_tolerance`, `contact_type`, `offset_search`, `contacts`, `thin_walls`, `safety_basis`, `keep_results`, `adaptive_refinement`, `local_mesh_controls`, `simplify`, `type`, `shape`, `airflow`. The example below shows a real one.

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

## Example 2: a Shape Optimization study: 35 % of the weight, both sides the same, safety factor 3

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {"type": "shape_optimization"}},
  {"tool": "add_constraint", "args": {"kind": "fixed", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}},
  {"tool": "add_load", "args": {"kind": "force", "on": [{"face": {"normal": [1, 0, 0], "count": 1}}], "magnitude": 500, "direction": "vector", "vector": [0, 0, -1]}},
  {"tool": "study_settings", "args": {"shape": {"percent": 60, "cube": 2.5}}}
]
```

The call:

```json
{"tool": "study_settings", "args": {"shape": {"percent": 35, "mirror": ["y"], "safety": 3}}}
```

The answer:

```text
Study 1 - Shape Optimization: Stiffest at 35 % of the weight, same on both sides in Y.
{"study":"Study 1 - Shape Optimization",
"id":"SimStudy",
"type":"shape_optimization",
"shape":{"goal":"stiff","percent":35,"safety":3,"movement":0,"thinnest":0,"detail":"medium","cube":2.5,"keep_loaded":true,"depth":0,"mirror":["y"],"make":"any"},
"gravity":false}
```

## Example 3: an Electronics Cooling study: a warm room, air under the board too, a first look

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "length": 80, "width": 50, "height": 1.6, "name": "Board"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": 32, "y": 17, "offset": 1.6, "length": 16, "width": 16, "height": 2, "operation": "new_body", "name": "Chip"}},
  {"tool": "physical_material", "args": {"body": "Board", "material": "fibreglass"}},
  {"tool": "physical_material", "args": {"body": "Chip", "material": "aluminium_6061"}},
  {"tool": "create_study", "args": {"type": "electronics_cooling"}},
  {"tool": "add_load", "args": {"kind": "part_heat", "on": [{"body": "Chip"}], "options": {"power": 1, "limited": true, "limit": 85}}},
  {"tool": "add_load", "args": {"kind": "circuit_board", "on": [{"body": "Board"}], "options": {"layers": 4}}}
]
```

The call:

```json
{"tool": "study_settings", "args": {"airflow": {"room": 35, "stands": "free", "grid": "fast"}}}
```

The answer:

```text
Done: Study 1 - Electronics Cooling's settings changed.
{"study":"Study 1 - Electronics Cooling",
"id":"SimStudy",
"type":"electronics_cooling",
"airflow":{"room":35,"natural":true,"down":[0,0,-1],"stands":"free","radiation":true,"altitude":0,"grid":"fast"},
"keep_results":true}
```

## More argument examples

- the settings as they are:
  `{}`
- a finer mesh and gravity on:
  `{"mesh_size": 5, "gravity": true}`
- the lid may lift off the box:
  `{"contacts": [{"bodies": ["Lid", "Box"], "type": "separation"}]}`
- nonlinear_static: loaded, then let go:
  `{"steps": 20, "load_curve": "unload"}`

## See also

- Recipe: [does the fan keep the chip cool enough? (Electronics Cooling)](fission180://docs/recipes/electronics-cooling.md)
- Recipe: [how hot does it get, and at what speed does it hum? (Thermal, Modal, Thermal Stress, Buckling)](fission180://docs/recipes/heat-and-vibration.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
