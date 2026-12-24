# `create_optimized_body`: Create optimized body

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > RESULTS > SHAPE OPTIMIZATION > Create Body. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Create optimized body". Needs an open design.

## What it does

Put the shape a solved shape_optimization study found into the design. as solid (default): a body with one timeline step, and the Static Stress study that checks it, solved; mesh: the fine smooth surface as a mesh body for a 3D printer. The original body is hidden, not changed. One undo step. A shape that is weaker than asked for is refused unless weak_too is true: say so to the person then.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `as` | `solid` \| `mesh` |  | `"solid"` |  | what it becomes |
| `check` | boolean |  | `true` |  | solid: solve its check (true) |
| `weak_too` | boolean |  | `false` |  | also when the check says it is too weak |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the shape found as a body, checked

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {"type": "shape_optimization"}},
  {"tool": "add_constraint", "args": {"kind": "fixed", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}},
  {"tool": "add_load", "args": {"kind": "force", "on": [{"face": {"normal": [1, 0, 0], "count": 1}}], "magnitude": 200, "direction": "vector", "vector": [0, 0, -1]}},
  {"tool": "study_settings", "args": {"shape": {"percent": 60, "cube": 2.5}}},
  {"tool": "solve_study", "args": {}}
]
```

The call:

```json
{"tool": "create_optimized_body", "args": {}}
```

The answer:

```text
Done: 'Body1, optimized' (id 'Body001') is in the design, 113.9 g; the original is hidden. Check of Body1, optimized (id 'SimStudy001'): solved, study_results has its numbers.
```

## More argument examples

- the newest study's shape as a body, checked:
  `{}`
- for the 3D printer:
  `{"as": "mesh"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
