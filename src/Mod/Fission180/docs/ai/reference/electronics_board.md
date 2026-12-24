# `electronics_board`: 2D PCB

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > 2D PCB. Category: Electronics. Changes the design (one undo step). Its undo step is named like "AI: Board: outline, arrange, pour". Needs an open design.

## What it does

Make or change the board: ops is a list, done in order as one undo step; when one cannot be done nothing is changed. The parts and their connections come from the schematic. The usual order: outline, arrange, a look (electronics_picture), place for what should stand elsewhere, rules or net_class, pour GND, autoroute, electronics_check. outline: size [w, h] (radius: of its corners) with its lower left corner at `at` (default [0, 0]), or points, or a round one: diameter about at. cutout: the same, inside it. hole: a mounting hole at, diameter (M3: 3.2), pad: a copper ring. layers: count (2, 4...), thickness. arrange: places all parts (or refs) for you, and draws an outline that fits when there is none. place: refs to at or by, angle, side front or back; the tracks on it follow. lock: on false unlocks; nets: their traces; everything: all parts. route: from a pad to a pad, or along points: [x, y], or [x, y, layer] for a via there; without points it finds the way itself; net alone routes all of that net. route_pair: a differential pair (D+ and D-, CLK_P and CLK_N), from a pad of one to the pad of the same signal; points: where both change the layer over vias. fanout: a via at each surface pad of refs, or of net. autoroute: every net (or nets) that is still open. via. pour: copper of a net on layers (default: the back), the whole board or inside points. keepout: no tracks, vias or pour inside points. unroute: takes tracks and vias away (at: from pad to pad there). rules: the maker's smallest clearance, width, edge distance, ring, via and drill. net_class: width, clearance and via for nets. text: on the silkscreen. delete: a hole (refs), or what lies at a point. replace: another footprint with the same pins. dimension: the distance between two points, its line through at; way: parallel, horizontal or vertical. draw: a shape on the silkscreen or another layer. slice: cuts every trace the line between two points crosses, width: the gap. split: the trace at a place in two. miter: its corner there is cut off, radius from it, or rounded (way round). optimize: pieces in one line become one. stitch: vias every pitch (2.54) between a net's pours on two layers. Coordinates: mm, x to the right, y up. Layers: F.Cu (top), In1.Cu..., B.Cu (bottom), F.SilkS. The answer says what is still not routed.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `ops` (required) | array of objects |  |  | at least 1 item(s), at most 1000 item(s) | the operations, in order |
| `design` | string |  |  |  | with several: its name |

## Answer

A plain sentence, then JSON with: `parts`, `board`, `routed`, `not_routed`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: ops is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a board of 30 x 20 mm, its parts placed, ground on the back, all routed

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
{"tool": "electronics_board", "args": {"ops": [{"do": "outline", "size": [30, 20], "radius": 2}, {"do": "arrange"}, {"do": "pour", "net": "GND", "layers": ["B.Cu"]}, {"do": "autoroute"}]}}
```

The answer:

```text
Lamp: the board is changed (one undo step).
{"parts":{"D1":[19.5,16.5,270],"J1":[12.5,17.5,270],"R1":[17,16.5,270]},
"board":{"size":[30,20],"lower_left":[0,0]},
"routed":{"nets":["+5V","GND","LED_A"],"tracks":5,"vias":1},
"not_routed":"nothing: every net is routed"}
```

## Example 2: the same by hand: every place given, one track from pad to pad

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
{"tool": "electronics_board", "args": {"ops": [{"do": "outline", "size": [30, 20]}, {"do": "place", "refs": ["J1"], "at": [4, 10], "angle": 90}, {"do": "place", "refs": ["R1"], "at": [14, 13]}, {"do": "place", "refs": ["D1"], "at": [22, 13]}, {"do": "route", "from": "R1.2", "to": "D1.A", "width": 0.4}]}}
```

The answer:

```text
Lamp: the board is changed (one undo step).
{"parts":{"D1":[22,13,0],"J1":[4,10,90],"R1":[14,13,0]},
"board":{"size":[30,20],"lower_left":[0,0]},
"routed":{"nets":["LED_A"],"tracks":3,"vias":0},
"not_routed":["GND: D1.1 - J1.2","+5V: J1.1 - R1.1"]}
```

## More argument examples

- a first board from the schematic:
  `{"ops": [{"do": "arrange"}, {"do": "pour", "net": "GND", "layers": ["B.Cu"]}, {"do": "autoroute"}]}`
- a 40 x 25 mm board, the connector at its left edge:
  `{"ops": [{"do": "outline", "size": [40, 25], "radius": 2}, {"do": "place", "refs": ["J1"], "at": [4, 12.5], "angle": 90}]}`
- wide supply tracks, one of them routed:
  `{"ops": [{"do": "net_class", "name": "Power", "nets": ["+5V", "GND"], "width": 0.6}, {"do": "route", "from": "J1.1", "to": "R1.1"}]}`
- the parts stay where they are; a ring on the silkscreen:
  `{"ops": [{"do": "lock", "everything": true}, {"do": "draw", "shape": "circle", "points": [[5, 5], [7, 5]]}]}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
