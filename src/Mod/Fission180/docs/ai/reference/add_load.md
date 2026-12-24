# `add_load`: Structural load

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP > LOADS > Structural Loads / Thermal Loads. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Force load". Needs an open design.

## What it does

Push on part of the model in a study (Fusion's structural loads). kind: force (N; direction normal pushes into each picked face, Fusion's default; vector gives [x, y, z]; several picks share the force by area unless per_entity gives each one the whole force), pressure (MPa, always into the faces; negative pulls), moment (N mm about the first face's normal or about vector, spread over the faces as a twist that keeps them deformable; per_entity: each face gets the whole moment), bearing (N, round faces: a pin or shaft pressing along vector, most in the middle of the loaded half and never pulling), remote_force (N along vector acting from point [x, y, z] mm, carried to the faces with its lever arm), remote_moment (N mm about vector, carried to the faces), hydrostatic (a fluid against the faces: magnitude is its density in kg/m3, water 1000; point is any point of its surface, vector the way down; the pressure grows with depth and is nothing above the surface). limit (mm): a force along vector only on the circle of that radius about point on one face (Fusion's Limit Target: a foot, a washer). flip reverses it. on: where it acts, a list of picks: {"face": selector}, {"edge": selector} or {"vertex": {"at": ...}} on a body, with "of": the body (or a step in it; default the active body). Every face / edge / corner a selector picks is used (give count). Gravity is in study_settings. By mass, needing densities: linear_global (magnitude mm/s2 along vector, on every body), angular_global (options velocity rad/s, acceleration rad/s2; axis through point along vector, or on = a round face), point_mass (options mass kg, at point, carried by on), point_mass_auto (on: the {body} it replaces and the faces that carry it). The speed whole bodies have when an event starts (on: {body}): linear_velocity (vector is the speed in mm/s, [0, 0, -4429] after a fall of 1 m; drop_test does that), angular_velocity (options velocity rad/s, axis, point; without a point about the body's middle). Thermal and Thermal Stress studies: applied_temperature (options temperature °C; faces, edges, corners or a {body}), heat_source (magnitude W, below 0 takes heat away; or options spread area with flux W/m2), convection (options film W/(m2 K): still air 5 to 25, a fan 25 to 250, water 100 to 10000; ambient °C; faces, or a {body}: its whole outside but for the faces with a heat load of their own, also when it gets more faces later), radiation (options emissivity 0 to 1, ambient °C; faces or a {body}), internal_heat (magnitude W made inside a {body}). Thermal takes only these. injection_location (injection_molding studies only): where the plastic comes in, the part's nearest place to point (or on: the middle of a face or edge, a corner). electronics_cooling takes only these, all values in options: part_heat (on {body}: power W in it, limit °C: the most it may have, limited false: none), fan (on a hole's round wall, a flat face or a fan {body}: given flow with flow m³/h, or given curve with free_flow m³/h and stall Pa from its data sheet; it blows into the case, flip: out), vent (on a grille's face or holes: free % open and hole mm, one hole's width: leave both out where the holes are drawn, they are measured; filter Pa at 1 m/s; a plain hole needs none), circuit_board (on {body}: layers, copper µm, coverage %), temperature_limit (limit °C), surface_finish (emissivity). Curve (nonlinear_static): how much of it is on along the steps, [[0, 0], [0.5, 1], [1, 0]]: rows of time 0 to 1 and share of its size; ramp, unload (on, and off again) or study (follows the study's own load_curve: the default); quasi_static: the time counts steps (1 = the end of step 1), [[0, 0], [1, 1], [2, 0]] pushes in step 1 and goes back in step 2 (unload); without one it comes on in step 1 and stays; event: the time is in s; without one a movement goes evenly to the end of the event, a load or a velocity is whole from the start on; not for loads by mass.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `load_case` | string |  |  |  | its load case (name; default: the active one) |
| `kind` (required) | `force` \| `pressure` \| `moment` \| `bearing` \| `remote_force` \| `remote_moment` \| `hydrostatic` \| `linear_global` \| `angular_global` \| `point_mass` \| `point_mass_auto` \| `linear_velocity` \| `angular_velocity` \| `applied_temperature` \| `heat_source` \| `convection` \| `radiation` \| `internal_heat` \| `injection_location` \| `part_heat` \| `fan` \| `vent` \| `circuit_board` \| `temperature_limit` \| `surface_finish` |  |  |  | the kind of load |
| `on` | array of objects |  |  | at least 1 item(s) | where it pushes |
| `magnitude` | number or string |  |  |  | N (force, bearing, remote_force), MPa (pressure), N mm (moment, remote_moment), kg/m3 (hydrostatic) or W (heat_source, internal_heat) |
| `direction` | `normal` \| `vector` |  | `"normal"` |  | force / moment: along the face's normal or along vector |
| `vector` | array of 3 numbers |  |  |  | the direction [x, y, z] (design axes) |
| `point` | array of 3 numbers | mm |  |  | remote_force: where it acts from; hydrostatic: a point of the fluid's surface; with limit: the middle of the circle (mm) |
| `limit` | number or string |  |  | > 0 | force: only within this radius of point (mm) |
| `per_entity` | boolean |  | `false` |  | force / moment: every pick gets the whole value |
| `options` | object |  |  |  | mass, thermal and cooling loads, speeds: their options |
| `flip` | boolean |  | `false` |  | reverse the direction |
| `curve` | string or array |  |  |  | nonlinear_static: how it comes on: [[time 0..1, share], ...], ramp, unload or study |
| `label` | string |  |  |  | its name (default: Force 1) |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: kind is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: 2 kN down on its right end

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {}},
  {"tool": "add_constraint", "args": {"kind": "fixed", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}}
]
```

The call:

```json
{"tool": "add_load", "args": {"kind": "force", "on": [{"face": {"normal": [1, 0, 0], "count": 1}}], "magnitude": 2000, "direction": "vector", "vector": [0, 0, -1]}}
```

The answer:

```text
Done: Force 2000 N 'Force 1' (id 'SimItem001') in Study 1 - Static Stress, on Body.Face2.
```

## Example 2: room air over the top of a plate that is hot at one end (a Thermal study)

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {"type": "thermal"}},
  {"tool": "add_load", "args": {"kind": "applied_temperature", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}], "options": {"temperature": 80}}}
]
```

The call:

```json
{"tool": "add_load", "args": {"kind": "convection", "on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "options": {"film": 25, "ambient": 20}}}
```

The answer:

```text
Done: Convection 25 W/(m² K), 20 °C 'Convection 1' (id 'SimItem001') in Study 1 - Thermal, on Body.Face6.
```

## Example 3: a chip that makes 1 W and may get 85 °C hot (an Electronics Cooling study)

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "length": 80, "width": 50, "height": 1.6, "name": "Board"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": 32, "y": 17, "offset": 1.6, "length": 16, "width": 16, "height": 2, "operation": "new_body", "name": "Chip"}},
  {"tool": "physical_material", "args": {"body": "Board", "material": "fibreglass"}},
  {"tool": "physical_material", "args": {"body": "Chip", "material": "aluminium_6061"}},
  {"tool": "create_study", "args": {"type": "electronics_cooling"}}
]
```

The call:

```json
{"tool": "add_load", "args": {"kind": "part_heat", "on": [{"body": "Chip"}], "options": {"power": 1, "limited": true, "limit": 85}}}
```

The answer:

```text
Done: Heat Source 1 W, at most 85 °C 'Heat Source 1' (id 'SimItem') in Study 1 - Electronics Cooling, on Body001.
```

## More argument examples

- 200 N pressing down on the top face:
  `{"kind": "force", "on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "magnitude": 200, "direction": "vector", "vector": [0, 0, -1]}`
- 2 MPa inside a bore:
  `{"kind": "pressure", "on": [{"face": {"type": "cylinder", "count": 1}}], "magnitude": 2}`
- 5 N m twisting the end of a shaft about its axis:
  `{"kind": "moment", "on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "magnitude": 5000}`
- a pin pulling a lug's hole upward with 1 kN:
  `{"kind": "bearing", "on": [{"face": {"type": "cylinder", "count": 1}}], "magnitude": 1000, "vector": [0, 0, 1]}`
- 100 N hanging 50 mm beyond the end face:
  `{"kind": "remote_force", "on": [{"face": {"normal": [1, 0, 0], "count": 1}}], "magnitude": 100, "vector": [0, 0, -1], "point": [150, 5, 5]}`
- 50 N on an 8 mm wide spot of the top face:
  `{"kind": "force", "on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "magnitude": 50, "vector": [0, 0, -1], "limit": 4, "point": [20, 10, 10]}`
- still room air over the top face:
  `{"kind": "convection", "on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "options": {"film": 10, "ambient": 25}}`
- a small fan blowing over a whole heat sink:
  `{"kind": "convection", "on": [{"body": "Extrude1"}], "options": {"film": 40}}`

## See also

- Recipe: [does the fan keep the chip cool enough? (Electronics Cooling)](fission180://docs/recipes/electronics-cooling.md)
- Recipe: [how hot does it get, and at what speed does it hum? (Thermal, Modal, Thermal Stress, Buckling)](fission180://docs/recipes/heat-and-vibration.md)
- Recipe: [is this bracket strong enough? (Static Stress)](fission180://docs/recipes/static-stress.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
