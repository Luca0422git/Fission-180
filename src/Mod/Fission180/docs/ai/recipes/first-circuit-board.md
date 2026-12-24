# Recipe: a circuit board, from the parts to the files for its maker

Tags: electronics, circuit, board, pcb, schematic, led, resistor, connector, 555, blinker, regulator, usb, microcontroller, gerber, kicad, routing, 4 layers

The electronics tools work by names: parts are `R1`, pins `R1.1` or `U1.VCC`, nets `GND`. A schematic and its
board are one design: a part placed in the schematic is on the board at once. Every call in this recipe was run by
Fission 180's tests; `expect` is what the answer must contain, not a tool argument.

How to work:

- Think the circuit out first, as a list: each part with the net of each of its pins. Then **one** `electronics_schematic`
  call with all of them. Give no places: the parts are laid out so that a person can read it.
- Part names come from `electronics_library`, never from memory. `action: show` tells a part's pins; read them before
  you connect a chip.
- A part that is not there: `action: make`, with the sizes and pins **from its data sheet**. Ask the person for it.
- Values the person has to know about (which LED, how much current, which voltage) are theirs to say.
- Check after each half: `electronics_check` with `erc` after the schematic, everything after the board. Then look at it:
  `electronics_picture`.
- The files go to a maker, who makes what they say. Say what you chose (thickness, layers, smallest track), and
  let the person look before they order.

## 1. An LED with its resistor and a connector

The resistor: (5 V - 2 V) / 330 ohm = 9 mA, plenty for a small LED. `PWR_FLAG` tells the check that the supply comes in
through the connector.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Lamp"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}},
  {"tool": "electronics_library", "args": {"words": "led 0805"}, "expect": {"contains": ["LED 0805"]}},
  {"tool": "electronics_schematic", "args": {"ops": [
    {"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}},
    {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}},
    {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}},
    {"do": "place", "part": "PWR_FLAG", "nets": {"1": "+5V"}},
    {"do": "place", "part": "PWR_FLAG", "nets": {"1": "GND"}}]},
   "expect": {"json": {"nets.LED_A": ["D1.2", "R1.2"]}}},
  {"tool": "electronics_board", "args": {"ops": [
    {"do": "outline", "size": [30, 20], "radius": 2},
    {"do": "arrange"},
    {"do": "pour", "net": "GND", "layers": ["B.Cu"]},
    {"do": "autoroute"}]},
   "expect": {"json": {"board.size": [30, 20]}, "contains": ["nothing"]}},
  {"tool": "electronics_check", "args": {}, "expect": {"contains": ["Nothing to complain about"]}},
  {"tool": "electronics_picture", "args": {"view": "board", "width": 900}},
  {"tool": "electronics_export", "args": {"folder": "{tmp}/lamp", "zip": true}, "expect": {"contains": [".zip"]}}
]
```

The zip goes to the board maker as it is. The parts list and the positions are for whoever solders it.

## 2. In 3D, for a case

`electronics_to_design` makes the board a component. Ordinary tools measure it and build round it, and it follows
every change of the board.

```json fission180-calls
[
  {"tool": "electronics_to_design", "args": {}, "expect": {"json": {"parts": 3}}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}},
  {"tool": "electronics_board", "args": {"ops": [{"do": "outline", "size": [34, 20], "radius": 2}]},
   "expect": {"json": {"board.size": [34, 20]}}}
]
```

## 3. A case that keeps to the board

One pair of parameters, `length` and `depth`, gives both the board's edge and the case's. `outline` hangs the board on the sketch;
the case's sketch leaves a gap of 0.5 mm all round. The board lies 4 mm above the case's floor. Turn a number, and
both follow. `for_a_case` in the answer has the boxes of the connectors: that is where the case needs its openings.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Lamp in a case"}},
  {"tool": "set_parameter", "args": {"parameters": {"length": 30, "depth": 20, "gap": 0.5, "wall": 1.6}}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}},
  {"tool": "electronics_schematic", "args": {"ops": [
    {"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}},
    {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}},
    {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}}]}},
  {"tool": "create_sketch", "args": {"plane": "XY", "name": "Board edge", "geometry": [
    {"rect": [0, 0, "length", "depth"]}]}},
  {"tool": "electronics_to_design", "args": {"outline": "Board edge"}, "expect": {"json": {"parts": 3}}},
  {"tool": "electronics_board", "args": {"ops": [{"do": "arrange"}, {"do": "autoroute"}]},
   "expect": {"json": {"board.size": [30, 20]}, "contains": ["nothing"]}},
  {"tool": "new_body", "args": {"label": "Case"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": -5.6, "name": "Case outline", "geometry": [
    {"rect": ["-gap - wall", "-gap - wall", "length + gap + wall", "depth + gap + wall"]}]}},
  {"tool": "extrude", "args": {"profile": "Case outline", "distance": 20}, "expect": {"contains": ["34.2 x 24.2 x 20 mm"]}},
  {"tool": "shell", "args": {"faces": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}, "thickness": "wall"}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}},
  {"tool": "set_parameter", "args": {"parameters": {"length": 36}}},
  {"tool": "electronics_info", "args": {}, "expect": {"json": {"board.outline.size": [36, 20]}}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## 4. A blinker with a voltage regulator

Twelve parts: an NE555 that switches an LED about once a second, fed from 7 to 12 V through an LM7805. The pins are those
`electronics_library` shows. Each chip has its own 100 nF capacitor beside it. The net class makes the supply tracks
wider.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Blinker"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Blinker"}},
  {"tool": "electronics_library", "args": {"action": "show", "part": "NE555 SOIC-8"}, "expect": {"contains": ["THR"]}},
  {"tool": "electronics_schematic", "args": {"ops": [
    {"do": "place", "part": "Screw terminal 2", "ref": "J1", "nets": {"1": "+12V", "2": "GND"}},
    {"do": "place", "part": "LM7805", "ref": "U2", "nets": {"1": "+12V", "2": "GND", "3": "+5V"}},
    {"do": "place", "part": "Capacitor 0603", "ref": "C4", "value": "330nF", "nets": {"1": "+12V", "2": "GND"}},
    {"do": "place", "part": "Capacitor 0603", "ref": "C5", "value": "100nF", "nets": {"1": "+5V", "2": "GND"}},
    {"do": "place", "part": "NE555 SOIC-8", "ref": "U1", "nets": {"8": "+5V", "4": "+5V", "1": "GND", "2": "TIMING", "6": "TIMING", "7": "DIS", "5": "CV", "3": "OUT"}},
    {"do": "place", "part": "Resistor 0603", "ref": "R1", "value": "10k", "nets": {"1": "+5V", "2": "DIS"}},
    {"do": "place", "part": "Resistor 0603", "ref": "R2", "value": "47k", "nets": {"1": "DIS", "2": "TIMING"}},
    {"do": "place", "part": "Capacitor 0603", "ref": "C1", "value": "10uF", "nets": {"1": "TIMING", "2": "GND"}},
    {"do": "place", "part": "Capacitor 0603", "ref": "C2", "value": "10nF", "nets": {"1": "CV", "2": "GND"}},
    {"do": "place", "part": "Capacitor 0603", "ref": "C3", "value": "100nF", "nets": {"1": "+5V", "2": "GND"}},
    {"do": "place", "part": "Resistor 0603", "ref": "R3", "value": "330", "nets": {"1": "OUT", "2": "LED"}},
    {"do": "place", "part": "LED 0603", "ref": "D1", "nets": {"A": "LED", "K": "GND"}},
    {"do": "place", "part": "PWR_FLAG", "nets": {"1": "+12V"}},
    {"do": "place", "part": "PWR_FLAG", "nets": {"1": "GND"}}]},
   "expect": {"json": {"nets.TIMING.#": 4}}},
  {"tool": "electronics_picture", "args": {"view": "schematic"}},
  {"tool": "electronics_board", "args": {"ops": [
    {"do": "net_class", "name": "Power", "nets": ["+12V", "+5V", "GND"], "width": 0.5},
    {"do": "arrange"},
    {"do": "pour", "net": "GND", "layers": ["B.Cu"]},
    {"do": "autoroute"}]},
   "expect": {"contains": ["nothing"]}},
  {"tool": "electronics_check", "args": {}, "expect": {"contains": ["Nothing to complain about"]}}
]
```

## 5. A microcontroller on four layers

Two copper layers inside, one for ground and one for the supply, make room outside: `layers` before the pours. The USB
data pins stay open on purpose, and `no_connect` says so: the check then knows it was not forgotten. The
answer of `autoroute` names what found no way; then move a part or give the board more room, and route again.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Key"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Key", "layers": 4}},
  {"tool": "electronics_schematic", "args": {"ops": [
    {"do": "place", "part": "USB-C receptacle", "ref": "J1", "nets": {"A4": "+5V", "A9": "+5V", "B4": "+5V", "B9": "+5V", "A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND", "A5": "CC1", "B5": "CC2"}},
    {"do": "place", "part": "Resistor 0603", "ref": "R1", "value": "5.1k", "nets": {"1": "CC1", "2": "GND"}},
    {"do": "place", "part": "Resistor 0603", "ref": "R2", "value": "5.1k", "nets": {"1": "CC2", "2": "GND"}},
    {"do": "place", "part": "ATtiny85-20SU", "ref": "U1", "nets": {"8": "+5V", "4": "GND", "5": "MOSI", "6": "MISO", "7": "SCK", "1": "RESET", "2": "LED", "3": "BTN"}},
    {"do": "place", "part": "Capacitor 0603", "ref": "C1", "value": "100nF", "nets": {"1": "+5V", "2": "GND"}},
    {"do": "place", "part": "Resistor 0603", "ref": "R3", "value": "10k", "nets": {"1": "+5V", "2": "RESET"}},
    {"do": "place", "part": "Resistor 0603", "ref": "R4", "value": "330", "nets": {"1": "LED", "2": "LED_A"}},
    {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}},
    {"do": "place", "part": "Resistor 0603", "ref": "R5", "value": "10k", "nets": {"1": "+5V", "2": "BTN"}},
    {"do": "place", "part": "Pin header 2x03", "ref": "J2", "nets": {"1": "MISO", "2": "+5V", "3": "SCK", "4": "MOSI", "5": "RESET", "6": "GND"}},
    {"do": "place", "part": "Pin header 1x02", "ref": "J3", "nets": {"1": "BTN", "2": "GND"}},
    {"do": "no_connect", "pins": ["J1.A6", "J1.A7", "J1.B6", "J1.B7", "J1.A8", "J1.B8"]},
    {"do": "place", "part": "PWR_FLAG", "nets": {"1": "+5V"}},
    {"do": "place", "part": "PWR_FLAG", "nets": {"1": "GND"}}]}},
  {"tool": "electronics_board", "args": {"ops": [
    {"do": "arrange"},
    {"do": "pour", "net": "GND", "layers": ["In1.Cu"]},
    {"do": "pour", "net": "+5V", "layers": ["In2.Cu"]},
    {"do": "autoroute"}]},
   "expect": {"contains": ["nothing"]}},
  {"tool": "electronics_check", "args": {}, "expect": {"contains": ["Nothing to complain about"]}},
  {"tool": "electronics_info", "args": {"show": ["board"]}, "expect": {"contains": ["In1.Cu"]}}
]
```

## What often goes wrong

- *"D1.Q is no pin"*: pins go by the names or numbers `electronics_library` shows. An LED has `A` and `K`.
- *"... is on the net ... already"*: a pin can be on one net. `disconnect` it first, or `name_net` to give the net another name.
- `power_pin_not_driven`: the check sees a supply that nothing feeds. Coming in through a connector it needs a `PWR_FLAG`.
- A net that could not be routed: `electronics_picture` with its name in `nets` shows where the way is closed. Move the part that is in the way.
