# `electronics_export`: Manufacturing Files

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > MANUFACTURING > Export. Category: Electronics. Writes files. Needs an open design.

## What it does

Write an electronics design's files into a folder: gerber (the copper, mask, silkscreen and outline layers with the drill files: what a board maker needs; zip true packs them into the one file most makers take), bom (the parts list, CSV), positions (where a machine puts the parts, CSV), kicad (the whole project as KiCad files). Left out: gerber, bom, positions. The answer names every file. A board with errors is written all the same and the answer says so: run electronics_check first.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `folder` (required) | string |  |  |  | where (a full path; made when it is not there) |
| `what` | array of strings |  |  | at least 1 item(s), at most 4 item(s) | the files |
| `zip` | boolean |  | `false` |  | also one .zip for the board maker |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: folder is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## More argument examples

- everything to order the board and its parts:
  `{"folder": "~/boards/lamp", "zip": true}`
- as a KiCad project:
  `{"folder": "~/boards/lamp/kicad", "what": ["kicad"]}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
