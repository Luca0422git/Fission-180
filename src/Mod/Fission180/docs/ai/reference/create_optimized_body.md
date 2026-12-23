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
| `check` | boolean |  | `true` |  | solid: add and solve the Static Stress study (true) |
| `weak_too` | boolean |  | `false` |  | also when the check says it is too weak |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## More argument examples

- the newest study's shape as a body, checked:
  `{}`
- for the 3D printer:
  `{"as": "mesh"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
