# `electronics_info`: Electronics Info

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > Design Manager. Category: Electronics. Read-only. Needs an open design.

## What it does

Read an electronics design: its parts, nets, sheets, the board's size and layers, what is not connected or routed yet. show: parts (name, value, package, place on the sheet and on the board), nets (each with its pins), pins (of the parts in refs: number, name, what it does, net, place), board (outline, layers), routing (tracks and vias of nets), rules (clearances, widths, net classes), sheets. Left out: a summary. refs and nets narrow it down. Board coordinates are mm from the board's zero, x to the right, y up, as the window shows them.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `show` | array of strings |  |  | at least 1 item(s), at most 7 item(s) | what to tell (default: a summary) |
| `refs` | array of strings |  |  | at least 1 item(s), at most 500 item(s) | only these parts, ["U1"] |
| `nets` | array of strings |  |  | at least 1 item(s), at most 500 item(s) | only these nets |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## More argument examples

- a summary:
  `{}`
- every pin of U1 with its net:
  `{"show": ["pins"], "refs": ["U1"]}`
- one net, its pins and its copper:
  `{"show": ["nets", "routing"], "nets": ["GND"]}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
