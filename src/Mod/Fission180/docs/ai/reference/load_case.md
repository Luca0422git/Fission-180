# `load_case`: Load case

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP browser > Load Case (right-click). Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: New load case". Needs an open design.

## What it does

Fusion's load cases: one Static Stress study can hold several sets of constraints and loads (load cases) that share its bodies, materials, contacts and mesh; solve_study solves every one, study_results answers one at a time. action: list (the cases, which is active, their constraints and loads), new (an empty case, made active: add_constraint and add_load then go into it), clone (a copy of load_case with its constraints and loads), rename (load_case to name), delete (load_case with its items; a study keeps one), activate (load_case becomes the active one: the window's setup and results show it). study: the study's id or name (create_study answers it; default the newest study).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `action` (required) | `list` \| `new` \| `clone` \| `rename` \| `delete` \| `activate` |  |  |  | what to do |
| `load_case` | string |  |  |  | the load case (name or id; default: the active one) |
| `name` | string |  |  |  | new / clone / rename: its name (default: Load Case N) |

## Answer

A plain sentence, then JSON with: `study`, `load_cases`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: action is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a second load case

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
{"tool": "load_case", "args": {"action": "new", "name": "Lifted"}}
```

The answer:

```text
Done: new load case 'Lifted', active: add_constraint and add_load go into it.
{
 "study": "Study 1 - Static Stress",
 "load_cases": [
  {
   "load_case": "Load Case 1",
   "id": "1",
   "active": false,
   "constraints": [
    "Fixed 1"
   ],
   "loads": [
    "Force 1"
   ]
  },
  {
   "load_case": "Lifted",
   "id": "2",
   "active": true,
   "constraints": [],
   "loads": []
  }
 ]
}
```

## More argument examples

- a second load case:
  `{"action": "new", "name": "Lifted"}`
- the load cases:
  `{"action": "list"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
