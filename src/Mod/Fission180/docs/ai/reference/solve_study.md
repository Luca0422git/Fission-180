# `solve_study`: Solve study

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP > SOLVE > Solve. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Solve study". Needs an open design.

## What it does

Solve a study on this computer (Gmsh meshes it, CalculiX solves it; Fusion solves in Autodesk's cloud): 2 to 20 s for a simple part at the default mesh, minutes for a fine mesh, adaptive refinement or a part of thousands of faces (study_mesh first tells the node count: about 1 s per 10,000 nodes); Fission 180 waits until it is done (timeout, seconds: then it gives up) and says how long it took. An event study can take many minutes: a coarse mesh and a short event_duration first. Answers the main numbers: the lowest safety factor and where, the largest von Mises stress and displacement, the mesh size; for a nonlinear_static study what happened on the way; for the other types the frequencies, load factors or temperatures; study_results has everything. A solve is not an undo step; the last results stay when it fails. A shape_optimization study takes 1 to 20 minutes (give timeout): the new shape is always checked with a Static Stress solve, and the answer says how strong it is by that check.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `timeout` | number |  | `600` | > 0, <= 7200 | give up after this many seconds (an event study: 7200) |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: solve it

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {}},
  {"tool": "add_constraint", "args": {"kind": "fixed", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}},
  {"tool": "add_load", "args": {"kind": "force", "on": [{"face": {"normal": [1, 0, 0], "count": 1}}], "magnitude": 2000, "direction": "vector", "vector": [0, 0, -1]}}
]
```

The call:

```json
{"tool": "solve_study", "args": {}}
```

The answer:

```text
Done: Study 1 - Static Stress solved (1137 nodes, 528 elements; took 0.4 s). Lowest safety factor 1.27 at (6.121, 26.13, 10) mm on Body1: below 2. Largest von Mises stress 163.2 MPa, largest displacement 0.212 mm. study_results has every number, study_probe the values at points, on faces and on a section. The supports carry 2000 N in all (0, 0, 2000): that must be the load you meant.
```

## More argument examples

- solve the newest study:
  `{}`

## See also

- Recipe: [does the fan keep the chip cool enough? (Electronics Cooling)](fission180://docs/recipes/electronics-cooling.md)
- Recipe: [how hot does it get, and at what speed does it hum? (Thermal, Modal, Thermal Stress, Buckling)](fission180://docs/recipes/heat-and-vibration.md)
- Recipe: [is this bracket strong enough? (Static Stress)](fission180://docs/recipes/static-stress.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
