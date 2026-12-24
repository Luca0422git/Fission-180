# `study_results`: Study results

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > RESULTS (legend, Show Min / Max, Reaction Force, Results Details). Category: Simulation. Read-only. Needs an open design.

## What it does

The results of a study's last solve as numbers: the minimum and maximum of every result (safety factor, von Mises, 1st / 3rd principal and the stress components in MPa, displacement in mm, strain) with where they are [x, y, z] mm, per body (material, largest stress and displacement, lowest safety factor), the reaction force at every constraint (N), the mesh, and the verdict in a sentence (lowest safety factor against target: "lowest safety factor 1.4 at (x, y, z) on Body1: below 2"; below 1 the part would bend for good), Solver Data (mesh quality, how long the solve took) and, after adaptive refinement, the Convergence Plot's numbers. out_of_date: changed since the solve. results: only these keys. With several studies and none given it lists them. A study with several load cases answers the active one's (or load_case's) and lists them (load_cases). A modal study answers its modes (Hz, rigid: moving as a whole, share of the mass per axis), a buckling one its load factors (below 1 the loads buckle the part; below 0 it buckles when they are reversed), a thermal one temperatures (°C), heat flux (kW/m2) and heat: what each load gives or takes (W). Over time (study_settings heat_over_time): the moment at time, the coldest and hottest place at every moment, when it settles, and with reaches when the first place and all of it get to a temperature. Solved with shake, a modal study answers the swinging (shake, displacement and von_mises: the largest of a swing); mode shows one of its modes, at_hz other frequencies. An injection_molding study answers molding, an estimate (say so; a pressure is easily off by 30 %): whether it fills, time, pressure, clamp force, weight, cooling, weld lines and air traps with where. A nonlinear_static study answers every moment it kept (moments: how much of the load is on, the largest movement and stress, the permanent strain, the lowest safety factor, what the supports carry), followed_to (1: to the end; less: the solver could not follow it further, often because the part gave way there), yields_at, and the results at the moment at time (0 to 1 of the way; default the last). Its strain is the equivalent one; plastic_strain is what stays. A quasi_static study the same, its time counted in steps (1.5: half way through step 2), and forces: per constraint its force over the moments and the largest, with when: what it takes to push a snap fit in. An event study the same with its time in s, velocity and acceleration (mm/s, mm/s2), forces over the time with the highest and when, contact (when a rigid, fixed body such as a floor is touched and for how long), energy in mJ and whether it adds up. Go by the force: the acceleration of one place jumps about. electronics_cooling answers cooling: every part's hottest place against its limit, what fans and vents move, where the heat goes, how sure it is; settled false: the numbers are worth nothing. study_probe reads values at points, on faces and on a section.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `load_case` | string |  |  |  | which load case's results (name; default: the active one) |
| `mode` | integer |  |  | >= 1 | modal / buckling: which mode (default: the first that matters) |
| `time` | number |  |  | >= 0 | heat over time: the moment (s after the start) nearest to this; nonlinear_static: how far through its steps, 0 to 1; quasi_static: in steps, 1.5 is half way through step 2; event: s; injection_molding: s after the start (default: the one shown, at first the end) |
| `reaches` | number |  |  |  | heat over time: also when it reaches this temperature (°C) |
| `at_hz` | array of numbers |  |  | at least 1 item(s), at most 50 item(s) | a modal study solved with shake: how far it swings at these frequencies (no new solve) |
| `target` | number |  | `2.0` | > 0 | the safety factor the part should reach |
| `results` | array of strings |  |  | at least 1 item(s) | only these results (default: all) |

## Answer

A plain sentence, then JSON with: `study`, `id`, `type`, `solved`, `out_of_date`, `verdict`, `safety`, `results`, `bodies`, `reactions`, `loads_total`, `loads_arrived`, `mesh`, `safety_basis`, `notes`, `units`, `solver`, `solve_seconds`, `worth`, `modes`, `mode`, `shape_note`, `heat`, `time_s`, `moments`, `settled`, `settles_after_s`, `reaches`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: three results and the verdict

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {}},
  {"tool": "add_constraint", "args": {"kind": "fixed", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}},
  {"tool": "add_load", "args": {"kind": "force", "on": [{"face": {"normal": [1, 0, 0], "count": 1}}], "magnitude": 2000, "direction": "vector", "vector": [0, 0, -1]}},
  {"tool": "solve_study", "args": {}}
]
```

The call:

```json
{"tool": "study_results", "args": {"results": ["safety", "von_mises", "displacement"], "target": 2}}
```

The answer:

```text
Lowest safety factor 1.27 at (6.121, 26.13, 10) mm on Body1: below 2. The supports carry 2000 N in all (0, 0, 2000): that must be the load you meant.
{"study":"Study 1 - Static Stress",
"id":"SimStudy",
"type":"static_stress",
"solved":true,
"out_of_date":false,
"verdict":"Lowest safety factor 1.27 at (6.121, 26.13, 10) mm on Body1: below 2.",
"safety":{"lowest":1.2682905880492759,"at":[6.121,26.1309,10],"body":"Body1","target":2},
"results":{"safety":{"title":"Safety Factor","unit":"","min":1.2682905880492759,"min_at":[6.121,26.1309,10],"max":15,"max_at":[60,0,0]},
"von_mises":{"title":"Stress: Von Mises","unit":"MPa","min":0.8704580045044562,"min_at":[0,26.5958,5.0118],"max":163.21180804343996,"max_at":[6.121,26.1309,10]},
"displacement":{"title":"Displacement: Total","unit":"mm","min":0,"min_at":[0,0,0],"max":0.21201575620458465,"max_at":[60,20,0]}},
"bodies":{"Body1":{"basis":"yield","displacement_max":0.21201575620458465,"material":"Steel-Generic","name":"Body","safety_min":1.2682905880492759,"strength":207,"von_mises_max":163.21180804343996}},
"reactions":{"Fixed 1":{"middle":[0,20,5],
"moment":[0.0026251580844700584,-120000.00018328488,0.0019896238682122203],
"origin":[39999.99714665814,-120000.00030278492,0.0024676238681422547],
"total":1999.9997520000024,
"x":-2.3900000201138027e-05,
"y":0.00010369999988313339,
"z":1999.9997519999997}},
"loads_total":[0,0,-2000],
"loads_arrived":true,
"mesh":{"elements":528,"largest":13.167346157534286,"mesher":"gmsh","nodes":1137,"order":"parabolic","over_limit":0,"size":7.280109889280518,"smallest":4.296612122541806,"worst_aspect":5.295692544936329},
"safety_basis":"yield",
"notes":[],
"units":"mm, N, MPa",
"solver":{"Mesh":{"Nodes":"1,137",
"Degrees of freedom":"3,411",
"Elements":"528",
"Element order":"Parabolic (10-node tetrahedra)",
"Element size":"7.28 mm",
"Smallest element edge":"4.297 mm",
"Largest element edge":"13.17 mm",
"Worst aspect ratio":"5.3",
"Elements over the aspect ratio limit":"0",
"Mesher":"Gmsh"}},
"solve_seconds":0.7,
"worth":{"peak_at_support":null,"peak_in_sharp_corner":false,"supports_carry":{"total_n":1999.9997520000024,"xyz_n":[-2.3900000201138027e-05,0.00010369999988313339,1999.9997519999997]}}}
```

## Example 2: the modes of a Modal Frequencies study

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {"type": "modal"}},
  {"tool": "add_constraint", "args": {"kind": "fixed", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}},
  {"tool": "study_settings", "args": {"modes": 3}},
  {"tool": "solve_study", "args": {}}
]
```

The call:

```json
{"tool": "study_results", "args": {"results": ["mode"]}}
```

The answer:

```text
The lowest vibration is at 2281 Hz: something that shakes the part at about that rate makes it swing more and more (resonance).
{"study":"Study 1 - Modal Frequencies",
"id":"SimStudy",
"type":"modal",
"solved":true,
"out_of_date":false,
"verdict":"The lowest vibration is at 2281 Hz: something that shakes the part at about that rate makes it swing more and more (resonance).",
"modes":[
{"mode":1,"hz":2280.6,"moves_as_a_whole":false,"mass_share_xyz":[0,0,0.619]},
{"mode":2,"hz":6747.6,"moves_as_a_whole":false,"mass_share_xyz":[0,0,0]},
{"mode":3,"hz":7108.8,"moves_as_a_whole":false,"mass_share_xyz":[0,0.64,0]}],
"mode":1,
"shape_note":"a mode's shape has no size: its largest movement is 1",
"results":{"mode":{"title":"Mode Shape: Total","unit":"","min":0,"min_at":[0,0,0],"max":1,"max_at":[60,20,0]}},
"bodies":{"Body1":{"material":"Steel-Generic","mode_max":1,"name":"Body"}},
"mesh":{"elements":528,"largest":13.167346157534286,"mesher":"gmsh","nodes":1137,"order":"parabolic","over_limit":0,"size":7.280109889280518,"smallest":4.296612122541806,"worst_aspect":5.295692544936329},
"notes":[],
"solve_seconds":0.5}
```

## Example 3: the temperatures of a Thermal study, and where the heat goes

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {"type": "thermal"}},
  {"tool": "add_load", "args": {"kind": "applied_temperature", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}], "options": {"temperature": 80}}},
  {"tool": "add_load", "args": {"kind": "convection", "on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "options": {"film": 25, "ambient": 20}}},
  {"tool": "solve_study", "args": {}}
]
```

The call:

```json
{"tool": "study_results", "args": {"results": ["temperature"]}}
```

The answer:

```text
The temperatures go from 74.89 °C to 80 °C. 3.39 W go in, and leave again through Convection 1.
{"study":"Study 1 - Thermal",
"id":"SimStudy",
"type":"thermal",
"solved":true,
"out_of_date":false,
"verdict":"The temperatures go from 74.89 °C to 80 °C. 3.39 W go in, and leave again through Convection 1.",
"heat":{"into_w":3.3934,"out_w":3.3934,"adds_up":true,"loads":[{"load":"Applied Temperature 1","kind":"applied_temperature","watts":3.3934},{"load":"Convection 1","kind":"convection","watts":-3.3934}]},
"units":"°C, kW/m2, °C/mm, W",
"results":{"temperature":{"title":"Temperature","unit":"°C","min":74.894,"min_at":[60,0,10],"max":80,"max_at":[0,0,0]}},
"bodies":{"Body1":{"conductivity":50,"heat_flux_max":10.377300000000808,"material":"Steel-Generic","name":"Body","temperature_max":80,"temperature_min":74.894}},
"mesh":{"elements":528,"largest":13.167346157534286,"mesher":"gmsh","nodes":1137,"order":"parabolic","over_limit":0,"size":7.280109889280518,"smallest":4.296612122541806,"worst_aspect":5.295692544936329},
"notes":[],
"solve_seconds":0.3}
```

## Example 4: a Thermal study solved with heat over time: when it gets to 60 °C

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {"type": "thermal"}},
  {"tool": "add_load", "args": {"kind": "applied_temperature", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}], "options": {"temperature": 80}}},
  {"tool": "add_load", "args": {"kind": "convection", "on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "options": {"film": 25, "ambient": 20}}},
  {"tool": "solve_study", "args": {}},
  {"tool": "study_settings", "args": {"heat_over_time": {"duration": 600, "moments": 6}}},
  {"tool": "solve_study", "args": {}}
]
```

The call:

```json
{"tool": "study_results", "args": {"results": ["temperature"], "reaches": 60}}
```

The answer:

```text
After 10 min the temperatures go from 74.64 °C to 80 °C. It has settled after about 8 min 20 s. Since the start it has taken up 5.35 kJ of heat. The first place reaches 60 °C at once, all of it after 2 min 50 s.
{"study":"Study 1 - Thermal",
"id":"SimStudy",
"type":"thermal",
"solved":true,
"out_of_date":false,
"verdict":"After 10 min the temperatures go from 74.64 °C to 80 °C. It has settled after about 8 min 20 s. Since the start it has taken up 5.35 kJ of heat. The first place reaches 60 °C at once, all of it after 2 min 50 s.",
"heat":{"into_w":3.526,
"out_w":3.526,
"adds_up":true,
"loads":[{"load":"Applied Temperature 1","kind":"applied_temperature","watts":3.526},{"load":"Convection 1","kind":"convection","watts":-3.3838},{"load":"The model itself","kind":"stored","watts":-0.14229}]},
"units":"°C, kW/m2, °C/mm, W",
"time_s":600,
"moments":[
{"s":0,"min":20,"max":80},
{"s":100,"min":46.624,"max":80},
{"s":200,"min":63.785,"max":80},
{"s":300,"min":70.536,"max":80},
{"s":400,"min":73.194,"max":80},
{"s":500,"min":74.236,"max":80},
{"s":600,"min":74.642,"max":80}],
"settled":true,
"settles_after_s":500,
"reaches":{"temperature":60,"first_place_s":0,"everywhere_s":170.2},
"results":{"temperature":{"title":"Temperature","unit":"°C","min":74.642,"min_at":[60,0,10],"max":80,"max_at":[0,0,0]}},
"bodies":{"Body1":{"conductivity":50,"heat_flux_max":10.70850000000078,"material":"Steel-Generic","name":"Body","temperature_max":80,"temperature_min":74.642}},
"mesh":{"elements":528,"largest":13.167346157534286,"mesher":"gmsh","nodes":1137,"order":"parabolic","over_limit":0,"size":7.280109889280518,"smallest":4.296612122541806,"worst_aspect":5.295692544936329},
"notes":[],
"solve_seconds":2.7}
```

## More argument examples

- every number of the newest study's results:
  `{}`
- two results, target 1.5:
  `{"results": ["safety", "von_mises"], "target": 1.5}`
- heat over time: when does it get to 60 °C?:
  `{"reaches": 60}`
- nonlinear_static: the results half way through:
  `{"time": 0.5}`

## See also

- Recipe: [does the fan keep the chip cool enough? (Electronics Cooling)](fission180://docs/recipes/electronics-cooling.md)
- Recipe: [how hot does it get, and at what speed does it hum? (Thermal, Modal, Thermal Stress, Buckling)](fission180://docs/recipes/heat-and-vibration.md)
- Recipe: [is this bracket strong enough? (Static Stress)](fission180://docs/recipes/static-stress.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
