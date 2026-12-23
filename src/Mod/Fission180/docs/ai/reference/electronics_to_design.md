# `electronics_to_design`: 3D PCB

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > 3D PCB. Category: Electronics. Changes the design (one undo step). Its undo step is named like "AI: 3D PCB". Needs an open design.

## What it does

Put the board with its parts into the 3D design as a component (outline, holes, thickness, a 3D model for each part), to measure it, joint it and build its case round it: then move_copy, joint, shell and the other tools take it like any component. Its underside lies on the XY plane, the board's zero on the origin, x and y as on the board. Once it is there it follows every change of the board by itself; calling it again brings everything up to date. outline: a sketch of the design whose closed curves become the board's edge (inner ones: cut-outs), and stay it: a change of the sketch changes the board (follow false: taken once). own: the link ends, the outline stays. Then place the parts inside with electronics_board. The answer's for_a_case has the boxes of the board and its connectors and the screw holes, in the design's coordinates.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `outline` | string |  |  |  | a sketch (its id or name) that gives the outline, or "own" |
| `follow` | boolean |  | `true` |  | outline: the board follows the sketch from now on |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |

## Answer

A plain sentence, then JSON with: `component`, `label`, `parts`, `for_a_case`, `notes`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the board with its parts as a component, to build a case round it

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
{"tool": "electronics_to_design", "args": {}}
```

The answer:

```text
The board is in the 3D design, and follows every change from now on.
{"component":"Component",
"label":"Lamp PCB",
"parts":3,
"for_a_case":{"boxes":"[x1, y1, z1, x2, y2, z2] mm","all":[0,0,-1.4,30,20,10.14],"board_thickness":1.6,"connectors":{"J1":[9.96,16.23,-1.4,15.04,18.77,10.14]}}}
```

## Example 2: the board's edge from a sketch, and following it from now on

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}},
  {"tool": "electronics_schematic", "args": {"ops": [{"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}}, {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}}, {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}}]}},
  {"tool": "create_sketch", "args": {"plane": "XY", "name": "Board outline", "geometry": [{"rect": [0, 0, 40, 25]}]}}
]
```

The call:

```json
{"tool": "electronics_to_design", "args": {"outline": "Board outline"}}
```

The answer:

```text
The board is in the 3D design, and follows every change from now on. Its outline follows the sketch Board outline.
{"component":"Component",
"label":"Lamp PCB",
"parts":3,
"for_a_case":{"boxes":"[x1, y1, z1, x2, y2, z2] mm","all":[0,0,-1.4,40,25,10.14],"board_thickness":1.6,"connectors":{"J1":[5.58,4.77,-1.4,8.12,9.85,10.14]}},
"notes":["The board's zero is now the sketch's own: places of electronics_board count from there."]}
```

## More argument examples

- the board as a component:
  `{}`
- its edge from a sketch, and following it:
  `{"outline": "Board outline"}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
