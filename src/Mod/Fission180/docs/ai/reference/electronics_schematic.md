# `electronics_schematic`: Schematic

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > SCHEMATIC. Category: Electronics. Changes the design (one undo step). Its undo step is named like "AI: Schematic: place". Needs an open design.

## What it does

Draw or change the schematic: ops is a list, done in order as one undo step; when one cannot be done nothing is changed. Give a circuit the way a netlist does: place every part with nets {pin: net name}, or place, then connect. Without at the parts are laid out for you (signals left to right, supplies up, grounds down): wires at right angles, power symbols for GND, +5V, VCC and the like, labels where a wire would be long. The board follows by itself. place: part (a name of electronics_library), ref (else the next free: R1), value, nets, at, angle, mirror, unit, fields. connect: pins, all on one net; net names it; how: auto, wire, label or power. disconnect: pins (or a whole net) lose their wires. no_connect: pins left open on purpose (refs: every pin of these parts that is still free). wire: along points. label: a net's name at a pin or a point; kind local (this sheet), global (every sheet), sheet (up to the sheet above). name_net: net gets another name. move: refs to at, or by [dx, dy], turned to angle; wires follow. set: value, footprint, name (another R number), fields (Sim.Device: how it is simulated, - leaves it out), fitted. delete: parts, a net's wires, the wire, name or drawing at a place, or a whole sheet. sheet: a new sheet inside the first one, or another name for sheet. arrange: draws the sheet anew, the circuit stays the same. number: R1, R2... in order. text: a note. swap: two pins of a part that do the same, or the two units they are on, change places. replace: refs become another part, wires stay. bus: a bus along points, net its name, D[0..7]; breakout: its nets come out at a place, or the open pins of refs get nets with names. draw: a shape that joins nothing. miter: the corner at a place is cut off, or made again. split: a wire at the first point is led over the second. optimize: wires in one line become one. Sheet coordinates: mm, x to the right, y up, from the sheet's lower left corner; pins stand on a 1.27 mm grid. The answer says what changed in the nets and which pins are open.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `ops` (required) | array of objects |  |  | at least 1 item(s), at most 500 item(s) | the operations, in order |
| `design` | string |  |  |  | with several: its name |

## Answer

A plain sentence, then JSON with: `placed`, `nets`, `open_pins`, `new_on_board`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: ops is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a whole circuit given as nets: placed and wired by itself, and on the board

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}}
]
```

The call:

```json
{"tool": "electronics_schematic", "args": {"ops": [{"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}}, {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}}, {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}}]}}
```

The answer:

```text
Lamp: the schematic is changed (one undo step).
{"placed":{"D1":"Red [LED_0805]","J1":"Header 1x02 [PinHeader_1x02_2.54mm]","R1":"330 [R_0805]"},
"nets":{"+5V":["J1.1","R1.1"],"LED_A":["D1.2","R1.2"],"GND":["D1.1","J1.2"]},
"open_pins":[],
"new_on_board":["D1","J1","R1"]}
```

## More argument examples

- a whole circuit: a connector, a resistor and an LED:
  `{"ops": [{"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}}, {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}}, {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}}]}`
- a wire from pin to pin:
  `{"ops": [{"do": "connect", "pins": ["R1.2", "D1.A"]}]}`
- a value, and the sheet drawn anew:
  `{"ops": [{"do": "set", "refs": ["R1"], "value": "470"}, {"do": "arrange"}]}`
- two pins that do the same change places:
  `{"ops": [{"do": "swap", "pins": ["R1.1", "R1.2"]}]}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
