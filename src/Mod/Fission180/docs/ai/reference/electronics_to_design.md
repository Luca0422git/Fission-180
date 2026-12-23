# `electronics_to_design`: 3D PCB

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > 3D PCB. Category: Electronics. Changes the design (one undo step). Its undo step is named like "AI: 3D PCB". Needs an open design.

## What it does

Put the board with its parts into the 3D design as a component (outline, holes, thickness, a 3D model for each part), to measure it, joint it and build its case round it: then move_copy, joint, shell and the other tools take it like any component. Its underside lies on the XY plane, the board's zero on the origin, x and y as on the board. Once it is there it follows every change of the board by itself; calling it again brings everything up to date.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `design` | string |  |  |  | which electronics design (its name); only needed with several |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## More argument examples

- the board as a component:
  `{}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
