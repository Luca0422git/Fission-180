# `electronics_design`: Electronics Design

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > New Electronics Design. Category: Electronics. Changes the design (one undo step). Its undo step is named like "AI: New Electronics Design". Needs nothing.

## What it does

Start an electronics design (a schematic and its board, always linked) in the open design, or open a KiCad project or an EAGLE design as one. action new: an empty one with 2, 4 or more copper layers. open: path is a .kicad_pro, .kicad_sch or .kicad_pcb file, a .pro or .sch of KiCad 5, or a .sch or .brd of EAGLE 6 or newer (the other one beside it comes along); the schematic, the board, the footprints and the rules come in, and the answer says what of it Fission 180 keeps but does not understand. rename; delete: the whole electronics design with its 3D board (only when the person asks; Undo brings it back). Then: electronics_schematic draws the circuit, electronics_board makes the board, electronics_check checks both, electronics_export writes the maker's files, electronics_to_design puts the board into the 3D design; electronics_info reads what is there. Everything goes by names: parts R1, pins R1.1 or U1.VCC, nets GND.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `action` | `new` \| `open` \| `rename` \| `delete` |  | `"new"` |  | what to do |
| `name` | string |  |  |  | the design's (new) name |
| `layers` | integer |  | `2` | >= 2, <= 32 | new: copper layers |
| `design` | string |  |  |  | with several: its name |
| `path` | string |  |  |  | open: the KiCad or EAGLE file (full path) |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: an empty schematic and a board of two copper layers

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}}
```

The answer:

```text
Lamp is there: an empty schematic and an empty board with 2 copper layers. Next: electronics_schematic with the parts and their nets.
```

## More argument examples

- an empty schematic and a 2-layer board:
  `{"action": "new", "name": "Lamp"}`
- a KiCad project:
  `{"action": "open", "path": "~/boards/sensor/sensor.kicad_pro"}`
- an EAGLE design, sensor.sch with it:
  `{"action": "open", "path": "~/boards/sensor/sensor.brd"}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
