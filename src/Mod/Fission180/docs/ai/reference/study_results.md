# `study_results`: Study results

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > RESULTS (legend, Show Min / Max, Reaction Force, Results Details). Category: Simulation. Read-only. Needs an open design.

## What it does

The results of a study's last solve as numbers: the minimum and maximum of every result (safety factor, von Mises, 1st / 3rd principal and the stress components in MPa, displacement in mm, strain) with where they are [x, y, z] mm, per body (material, largest stress and displacement, lowest safety factor), the reaction force at every constraint (N), the mesh, and the verdict in a sentence (lowest safety factor against target: "lowest safety factor 1.4 at (x, y, z) on Body1: below 2"; below 1 the part would bend for good), Solver Data (mesh quality, how long the solve took) and, after adaptive refinement, the Convergence Plot's numbers. out_of_date: changed since the solve. results: only these keys. With several studies and none given it lists them. A study with several load cases answers the active one's (or load_case's) and lists them (load_cases). A modal study answers its modes (Hz, rigid: moving as a whole, share of the mass per axis), a buckling one its load factors (below 1 the loads buckle the part; below 0 it buckles when they are reversed), a thermal one temperatures (°C), heat flux (kW/m2) and heat: what each load gives or takes (W). study_probe reads values at points, on faces and on a section. study: the study's id or name (create_study answers it; default the newest study).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `load_case` | string |  |  |  | which load case's results (name; default: the active one) |
| `mode` | integer |  |  | >= 1 | modal / buckling: which mode (default: the first that matters) |
| `target` | number |  | `2.0` | > 0 | the safety factor the part should reach |
| `results` | array of strings |  |  | at least 1 item(s) | only these results (default: all) |

## Answer

A plain sentence, then JSON with: `study`, `id`, `type`, `solved`, `out_of_date`, `verdict`, `safety`, `results`, `bodies`, `reactions`, `loads_total`, `loads_arrived`, `mesh`, `safety_basis`, `notes`, `units`, `solver`, `solve_seconds`, `worth`, `modes`, `mode`, `shape_note`, `heat`. The example below shows a real one.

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
"solve_seconds":0.3,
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
{"tool": "study_results", "args": {}}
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
{"mode":1,"hz":2280.6,"moves_as_a_whole":false,"mass_share_xyz":[1.03e-11,4.24e-10,0.619]},
{"mode":2,"hz":6747.6,"moves_as_a_whole":false,"mass_share_xyz":[7.97e-10,9.83e-08,1.07e-08]},
{"mode":3,"hz":7108.8,"moves_as_a_whole":false,"mass_share_xyz":[3.86e-10,0.64,2.68e-09]}],
"mode":1,
"shape_note":"a mode's shape has no size: its largest movement is 1",
"results":{"mode":{"title":"Mode Shape: Total","unit":"","min":0,"min_at":[0,0,0],"max":1,"max_at":[60,20,0]},
"mode_x":{"title":"Mode Shape: X","unit":"","min":-0.11304364310334766,"min_at":[60,3.3333,0],"max":0.11303952053242412,"max_at":[60,33.3333,10]},
"mode_y":{"title":"Mode Shape: Y","unit":"","min":-0.012749875095149278,"min_at":[13.3333,0,0],"max":0.012773442458928695,"max_at":[13.3333,0,10]},
"mode_z":{"title":"Mode Shape: Z","unit":"","min":-0.9937732049190138,"min_at":[60,20,5],"max":0.001022184589533559,"max_at":[2.5,40,4.8611]}},
"bodies":{"Body1":{"material":"Steel-Generic","mode_max":1,"name":"Body"}},
"mesh":{"elements":528,"largest":13.167346157534286,"mesher":"gmsh","nodes":1137,"order":"parabolic","over_limit":0,"size":7.280109889280518,"smallest":4.296612122541806,"worst_aspect":5.295692544936329},
"notes":[],
"solve_seconds":0.3}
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
{"tool": "study_results", "args": {"results": ["temperature", "heat_flux"]}}
```

The answer:

```text
The temperatures go from 74.89 °C to 80 °C. 3.39 W go in and out again, through Convection 1.
{"study":"Study 1 - Thermal",
"id":"SimStudy",
"type":"thermal",
"solved":true,
"out_of_date":false,
"verdict":"The temperatures go from 74.89 °C to 80 °C. 3.39 W go in and out again, through Convection 1.",
"heat":{"into_w":3.3934,"out_w":3.3934,"adds_up":true,"loads":[{"load":"Applied Temperature 1","kind":"applied_temperature","watts":3.3934},{"load":"Convection 1","kind":"convection","watts":-3.3934}]},
"units":"°C, kW/m2, °C/mm, W",
"results":{"temperature":{"title":"Temperature","unit":"°C","min":74.894,"min_at":[60,0,10],"max":80,"max_at":[0,0,0]},
"heat_flux":{"title":"Heat Flux: Total","unit":"kW/m²","min":9.961119709275458e-06,"min_at":[60,26.6667,0],"max":10.377300000000808,"max_at":[0,30,10]}},
"bodies":{"Body1":{"heat_flux_max":10.377300000000808,"material":"Steel-Generic","name":"Body","temperature_max":80,"temperature_min":74.894}},
"mesh":{"elements":528,"largest":13.167346157534286,"mesher":"gmsh","nodes":1137,"order":"parabolic","over_limit":0,"size":7.280109889280518,"smallest":4.296612122541806,"worst_aspect":5.295692544936329},
"notes":[],
"solve_seconds":0.3}
```

## More argument examples

- every number of the newest study's results:
  `{}`
- two results, target 1.5:
  `{"results": ["safety", "von_mises"], "target": 1.5}`

## See also

- Recipe: [how hot does it get, and at what speed does it hum? (Thermal, Modal, Thermal Stress, Buckling)](fission180://docs/recipes/heat-and-vibration.md)
- Recipe: [is this bracket strong enough? (Static Stress)](fission180://docs/recipes/static-stress.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
