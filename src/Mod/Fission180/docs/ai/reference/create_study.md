# `create_study`: New simulation study

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP > STUDY > New Simulation Study. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: New static stress study". Needs a solid body (one with a lattice in it will do).

## What it does

Make a simulation study. type: static_stress (default: how a part bends and where it is stressed), modal (the frequencies it vibrates at; needs no load, may be free), buckling (how many times its loads make it suddenly give way), thermal (how hot it gets, steady state) or thermal_stress (that, and the stress of it growing, with constraints and loads). shape_optimization: takes away the material a part does not need: hold and load it as in static_stress, study_settings shape (the weight wanted, symmetry, how it is made), preserve_region, solve_study (minutes), create_optimized_body. One body, one material. electronics_cooling: how hot the chips in a case get with the air moving round them, by itself or with fans: add_load part_heat for each chip, fan and vent where the case has them, circuit_board; study_settings airflow. Then where a part is held (add_constraint), what pushes on it or heats it (add_load, or gravity in study_settings), solve_study and study_results. The study uses each body's physical material (change it for the study only with set_study_material) and the bodies as they are now; bodies that touch (or are closer than 0.1 mm) are glued. bodies: the bodies it simulates (default: every solid body of the design, shown or hidden; not the tools a Combine used up). A body with a lattice is solved as a softer solid (static_stress; even solidity, equal cells): pick the faces of the solid it was made in. How far it moves is right to about 15 %; its walls' stress is NOT worked out: never call it strong enough. copy_of: a study to copy (the browser's Clone Study: its bodies, settings, materials, constraints, loads and mesh controls, no results; its type too), to try another material or load side by side. Answers the study's id. Linear static only: small deflections, materials that stay elastic and isotropic (set_study_material printed estimates a 3D print); results are a guide.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `type` | `static_stress` \| `modal` \| `buckling` \| `thermal` \| `thermal_stress` \| `shape_optimization` \| `electronics_cooling` |  | `"static_stress"` |  | what it finds out |
| `label` | string |  |  |  | its name (default "Study N - Static Stress") |
| `bodies` | array of strings |  |  | at least 1 item(s) | the bodies to simulate (default: every solid body, shown or hidden) |
| `copy_of` | string |  |  |  | a study (id or name) to copy instead of starting empty |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without a solid body (one with a lattice in it will do): `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a study of the plate

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}}
]
```

The call:

```json
{"tool": "create_study", "args": {}}
```

The answer:

```text
Done: new Static Stress study 'Study 1 - Static Stress' (id 'SimStudy') of Body1. Next: add_constraint (where it is held), add_load (what pushes on it), then solve_study.
```

## Example 2: at which frequencies the plate vibrates

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}}
]
```

The call:

```json
{"tool": "create_study", "args": {"type": "modal", "label": "Hum"}}
```

The answer:

```text
Done: new Modal Frequencies study 'Hum' (id 'SimStudy') of Body1. Next: add_constraint (where it is held; nothing: it vibrates free), then solve_study.
```

## More argument examples

- a study of every body:
  `{}`
- a study of one body:
  `{"label": "Bracket load", "bodies": ["Body"]}`
- at which frequencies it vibrates:
  `{"type": "modal"}`
- a copy to change:
  `{"copy_of": "Study 1 - Static Stress", "label": "In steel"}`

## See also

- Recipe: [does the fan keep the chip cool enough? (Electronics Cooling)](fission180://docs/recipes/electronics-cooling.md)
- Recipe: [how hot does it get, and at what speed does it hum? (Thermal, Modal, Thermal Stress, Buckling)](fission180://docs/recipes/heat-and-vibration.md)
- Recipe: [is this bracket strong enough? (Static Stress)](fission180://docs/recipes/static-stress.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
