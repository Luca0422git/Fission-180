# `solve_configurations`: Solve configurations

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP > SOLVE > Solve Configurations. Category: Simulation. Changes the design (one undo step), writes files. Its undo step is named like "AI: Solve configurations". Needs an open design.

## What it does

Which size is strong enough: solve a study for every configuration of the design and compare them. One table: each configuration's (or only those named) mass (kg) and the study's main numbers (static and thermal stress: lowest safety factor, largest von Mises stress MPa, largest displacement mm; modal: lowest frequency Hz; buckling: load factor; nonlinear_static: the worst over all its moments; thermal: hottest and coldest °C), which one is the worst, which reach the target and the lightest of those (a design with a lattice never does: its walls' stress is not known). A configuration that cannot be built or solved keeps its row with the reason. The design is not changed: the active configuration stays the active one, and it is not an undo step. The table is kept with the study; solve false reads it again without solving and says which rows are out of date. csv: also write it as a CSV file. Needs a design with configurations (edit_configurations) and a study that is set up; it takes as long as solve_study for each of them. study: the study's id or name (create_study answers it; default the newest study).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `configurations` | array of strings |  |  | at least 1 item(s) | default: all |
| `target` | number |  |  |  | what is asked of the part, kept with the study: the least safety factor or load factor (default 3), the least frequency in Hz, or the highest temperature in °C, by the study's type |
| `solve` | boolean |  | `true` |  | false: only read the kept table |
| `csv` | string |  |  |  | also write a CSV file (full path) |
| `timeout` | number |  | `1800` | > 0, <= 36000 | stop after this many seconds |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence, then JSON with: `study`, `type`, `target`, `configurations`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: which of three thicknesses has a safety factor of 2

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "edit_configurations", "args": {"action": "create"}},
  {"tool": "edit_configurations", "args": {"action": "add_columns", "columns": [{"kind": "size", "target": "Extrude1", "size": "Distance"}]}},
  {"tool": "edit_configurations", "args": {"action": "add", "name": "Thin", "values": {"c2": 5}}},
  {"tool": "edit_configurations", "args": {"action": "add", "name": "Thick", "values": {"c2": 15}}},
  {"tool": "create_study", "args": {}},
  {"tool": "add_constraint", "args": {"kind": "fixed", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}},
  {"tool": "add_load", "args": {"kind": "force", "on": [{"face": {"normal": [1, 0, 0], "count": 1}}], "magnitude": 2000, "direction": "vector", "vector": [0, 0, -1]}}
]
```

The call:

```json
{"tool": "solve_configurations", "args": {"target": 2}}
```

The answer:

```text
Study 1 - Static Stress: solved 3 of 3 configurations in 2.0 s. Thick reaches a safety factor of 2. Too weak: Example (1.268), Thin (0.3187). Below 1 the part bends for good: Thin.
{"study":"Study 1 - Static Stress",
"type":"static_stress",
"target":2,
"configurations":[
{"configuration":"Example","status":"Solved","mass_kg":0.1896,"safety_factor":1.2683,"max_stress_mpa":163.21,"max_movement_mm":0.21202,"good_enough":false,"worst":false,"out_of_date":false},
{"configuration":"Thin","status":"Solved","mass_kg":0.0948,"safety_factor":0.3187,"max_stress_mpa":649.51,"max_movement_mm":1.651,"good_enough":false,"worst":true,"out_of_date":false},
{"configuration":"Thick","status":"Solved","mass_kg":0.2844,"safety_factor":2.8284,"max_stress_mpa":73.186,"max_movement_mm":0.065434,"good_enough":true,"worst":false,"out_of_date":false}]}
```

## More argument examples

- the newest study, every configuration:
  `{"target": 2}`
- the kept table as a file:
  `{"solve": false, "csv": "~/reports/sizes.csv"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
