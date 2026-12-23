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

A plain sentence, then JSON with: `drc`, `findings`, `more`, `what_helps`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a board nobody has routed yet: what is open, and what helps

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}},
  {"tool": "electronics_schematic", "args": {"ops": [{"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}}, {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}}, {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}}]}}
]
```

The call:

```json
{"tool": "electronics_check", "args": {"which": "drc", "limit": 3}}
```

The answer:

```text
4 errors, 0 warnings.
{"drc":{"errors":4,"warnings":0},
"findings":[
{"check":"drc","rule":"invalid_outline","is":"error","text":"The board has no edge: nothing is drawn on the layer Edge.Cuts.","at":[0,0],"layer":"Edge.Cuts"},
{"check":"drc","rule":"unconnected_items","is":"error","text":"GND is not connected yet: pad 1 of D1 (GND) to pad 2 of J1 (GND).","at":[-14.835,-1]},
{"check":"drc","rule":"unconnected_items","is":"error","text":"/LED_A is not connected yet: pad 2 of D1 (/LED_A) to pad 2 of R1 (/LED_A).","at":[-12.965,-1]}],
"more":1,
"what_helps":{"invalid_outline":"The board's outline has to be one closed line: draw it anew, or close the gap.","unconnected_items":"Route a track between the two, or pour copper of this net over both."}}
```

## More argument examples

- everything:
  `{}`
- one rule:
  `{"which": "drc", "rules": ["clearance"]}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
