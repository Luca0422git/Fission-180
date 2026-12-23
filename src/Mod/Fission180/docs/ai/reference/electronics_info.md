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

A plain sentence, then JSON with: `name`, `parts`, `nets`, `sheets`, `open_pins`, `board`, `not_routed`, `pins`, `routing`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the summary

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}},
  {"tool": "electronics_schematic", "args": {"ops": [{"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}}, {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}}, {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}}]}},
  {"tool": "electronics_board", "args": {"ops": [{"do": "outline", "size": [30, 20], "radius": 2}, {"do": "arrange"}, {"do": "pour", "net": "GND", "layers": ["B.Cu"]}, {"do": "autoroute"}]}}
]
```

The call:

```json
{"tool": "electronics_info", "args": {}}
```

The answer:

```text
{"name":"Lamp","parts":3,"nets":3,"sheets":1,"open_pins":[],"board":{"outline":{"size":[30,20],"lower_left":[0,0]},"layers":["F.Cu","B.Cu"],"parts":3,"tracks":5,"vias":1,"pours":1},"not_routed":[]}
```

## Example 2: the pins of a part and the copper of a net

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}},
  {"tool": "electronics_schematic", "args": {"ops": [{"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}}, {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}}, {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}}]}},
  {"tool": "electronics_board", "args": {"ops": [{"do": "outline", "size": [30, 20], "radius": 2}, {"do": "arrange"}, {"do": "pour", "net": "GND", "layers": ["B.Cu"]}, {"do": "autoroute"}]}}
]
```

The call:

```json
{"tool": "electronics_info", "args": {"show": ["pins", "routing"], "refs": ["R1"], "nets": ["LED_A"]}}
```

The answer:

```text
{"pins":{"R1":[{"pin":"1","kind":"passive","net":"+5V","pad_at":[17,17.435]},{"pin":"2","kind":"passive","net":"LED_A","pad_at":[17,15.565]}]},
"routing":{"track":"[layer, width, x1, y1, x2, y2]","via":"[x, y, diameter, drill]","nets":{"LED_A":{"tracks":[["F.Cu",0.25,19.5,15.565,17,15.565]],"vias":[]}},"not_routed":[]}}
```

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
