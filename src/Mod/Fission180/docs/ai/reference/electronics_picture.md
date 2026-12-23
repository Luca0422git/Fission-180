# `electronics_picture`: Look at Schematic or Board

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > SCHEMATIC / 2D PCB. Category: Electronics. Writes files. Needs an open design.

## What it does

A picture of the schematic or the board, to see your own work: after every arrange and before every export. view: schematic (sheet: which one) or board. layers: only these of the board (F.Cu, B.Cu, F.SilkS...); nets are drawn bright; refs: the picture zooms to these parts. path: also saved there as a PNG.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `view` | `schematic` \| `board` |  | `"board"` |  | what to look at |
| `sheet` | string |  |  |  | the schematic's sheet (default: the first) |
| `layers` | array of strings |  |  | at least 1 item(s), at most 64 item(s) | only these of the board, ["F.Cu"] |
| `refs` | array of strings |  |  | at least 1 item(s), at most 200 item(s) | zoom to these parts |
| `nets` | array of strings |  |  | at least 1 item(s), at most 200 item(s) | show these nets bright |
| `width` | integer |  | `1200` | >= 200, <= 4000 | pixels |
| `path` | string |  |  |  | also write a PNG here (a full path) |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence, and the picture as a PNG image. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the board as an image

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
{"tool": "electronics_picture", "args": {"view": "board", "width": 600}}
```

The answer:

```text
The board of Lamp, 600 x 478.
```

With it, the picture itself: a 600 x 478 PNG (MCP image content).

## More argument examples

- the first sheet:
  `{"view": "schematic"}`
- the board, one net bright:
  `{"view": "board", "nets": ["GND"]}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
