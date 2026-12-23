# `electronics_board`: 2D PCB

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > 2D PCB. Category: Electronics. Changes the design (one undo step). Its undo step is named like "AI: Board: arrange, pour, autoroute". Needs an open design.

## What it does

Make or change the board: ops is a list, done in order as one undo step; when one cannot be done nothing is changed. The parts and their connections come from the schematic. The usual order: outline, arrange, a look (electronics_picture), place for what should stand elsewhere, rules or net_class, pour GND, autoroute, electronics_check. outline: size [w, h] (radius: of its corners) with its lower left corner at `at` (default [0, 0]), or points, or a round one: diameter about at. cutout: the same, inside it. hole: a mounting hole at, diameter (M3: 3.2), pad: a copper ring. layers: count (2, 4...), thickness. arrange: places all parts (or refs) for you, and draws an outline that fits when there is none. place: refs to at or by, angle, side front or back; the tracks on it follow. lock: on false unlocks. route: from a pad to a pad, or along points: [x, y], or [x, y, layer] for a via there; without points it finds the way itself; net alone routes all of that net. autoroute: every net (or nets) that is still open. via. pour: copper of a net on layers (default: the back), the whole board or inside points. keepout: no tracks, vias or pour inside points. unroute: takes tracks and vias away. rules: the maker's smallest clearance, width, edge distance, ring, via and drill. net_class: width, clearance and via for nets. text: on the silkscreen. delete: a hole (refs), or what lies at a point. Coordinates: mm, x to the right, y up. Layers: F.Cu (top), In1.Cu..., B.Cu (bottom), F.SilkS. The answer says what is still not routed.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `ops` (required) | array of objects |  |  | at least 1 item(s), at most 1000 item(s) | the operations, in order |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: ops is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## More argument examples

- a first board from the schematic:
  `{"ops": [{"do": "arrange"}, {"do": "pour", "net": "GND", "layers": ["B.Cu"]}, {"do": "autoroute"}]}`
- a 40 x 25 mm board, the connector at its left edge:
  `{"ops": [{"do": "outline", "size": [40, 25], "radius": 2}, {"do": "place", "refs": ["J1"], "at": [4, 12.5], "angle": 90}]}`
- wide supply tracks, one of them routed:
  `{"ops": [{"do": "net_class", "name": "Power", "nets": ["+5V", "GND"], "width": 0.6}, {"do": "route", "from": "J1.1", "to": "R1.1"}]}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
