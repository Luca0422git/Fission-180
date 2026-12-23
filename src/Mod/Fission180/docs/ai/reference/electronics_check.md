# `electronics_check`: ERC and DRC

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > VALIDATE > ERC, RULES > DRC. Category: Electronics. Read-only. Needs an open design.

## What it does

Check an electronics design: erc (the schematic: open pins, inputs nothing drives, outputs on each other, supplies nobody feeds), drc (the board: clearances, widths, holes, edges, silkscreen, parts on each other, what is not routed). All when left out. Each finding: the rule, error or warning, a sentence, where it is and what usually helps. Errors must go before the board is ordered; a warning can be right as it is. rules narrows it to some rules.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `which` | `all` \| `erc` \| `drc` |  | `"all"` |  | what to check |
| `rules` | array of strings |  |  | at least 1 item(s), at most 100 item(s) | only these, ["clearance", "unconnected_items"] |
| `limit` | integer |  | `40` | >= 1, <= 1000 | findings answered at most |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## More argument examples

- everything:
  `{}`
- one rule:
  `{"which": "drc", "rules": ["clearance"]}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
