# `electronics_library`: Electronics Library

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > LIBRARY > Library. Category: Electronics. Changes the design (one undo step). Its undo step is named like "AI: New Component ". Needs nothing.

## What it does

Find and make electronic parts. search: words ("resistor 0805", "usb c", "attiny"), all must fit; the answer has each part's name for electronics_schematic's place. Without words: the categories. show: one part with its pins (number, name, what it does), its pads and its size. make: a part of the design's own: a footprint that is there, or a package {family, sizes} made from a family's sizes in mm, with a symbol that is there (R, LED) or a box with your pins. A real part's sizes and pins come from its data sheet, never from memory: say in source which one. families: the packages that can be made and the sizes each takes. The name also finds it again: a part of the design comes before one of the library. search and show also look in My Library and the other libraries on this computer that are switched on (from says which); place takes the name as it is given, and copies the part into the design.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `action` | `search` \| `show` \| `make` \| `families` |  | `"search"` |  | what to do |
| `words` | string |  |  |  | search, families: words, all must fit |
| `category` | string |  |  |  | search: only this category |
| `part` | string |  |  |  | show: the part's name |
| `name` | string |  |  |  | make: the new part's name |
| `package` | object |  |  |  | make: a footprint made from sizes |
| `package.family` (required) | string |  |  |  | the family (action families) |
| `package.sizes` | object |  |  |  | its sizes by name: millimetres and counts |
| `footprint` | string |  |  |  | make: a footprint that is there |
| `symbol` | string |  |  |  | make: a symbol that is there |
| `pins` | array of objects |  |  | at least 1 item(s), at most 1000 item(s) | make: the pins of a symbol of its own |
| `value` | string |  |  |  | make: its value |
| `description` | string |  |  |  | make: what it is |
| `source` | string |  |  |  | make: where the sizes and pins are from |
| `prefix` | string |  |  |  | make: the letter of its names (R, U, J) |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |

## Answer

A plain sentence, then JSON with: `part`, `is`, `value`, `category`, `pins`, `footprint`. The example below shows a real one.

## Errors

- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the names of parts, for electronics_schematic

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}}
]
```

The call:

```json
{"tool": "electronics_library", "args": {"words": "led 0805"}}
```

The answer:

```text
5 parts:
[
{"part":"LED 0805","is":"Chip LED, size 0805, pad 1 is the cathode","footprint":"LED_0805"},
{"part":"LED 0805 green","is":"Chip LED, size 0805, green, pad 1 is the cathode","footprint":"LED_0805"},
{"part":"LED 0805 blue","is":"Chip LED, size 0805, blue, pad 1 is the cathode","footprint":"LED_0805"},
{"part":"LED 0805 yellow","is":"Chip LED, size 0805, yellow, pad 1 is the cathode","footprint":"LED_0805"},
{"part":"LED 0805 white","is":"Chip LED, size 0805, white, pad 1 is the cathode","footprint":"LED_0805"}]
```

## Example 2: its pins (A and K), its pads and its size

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}}
]
```

The call:

```json
{"tool": "electronics_library", "args": {"action": "show", "part": "LED 0805"}}
```

The answer:

```text
{"part":"LED 0805",
"is":"Chip LED, size 0805, pad 1 is the cathode",
"value":"Red",
"category":"Optoelectronics",
"pins":[{"pin":"1","name":"K","kind":"passive"},{"pin":"2","name":"A","kind":"passive"}],
"footprint":{"name":"LED_0805","needs_room":[3.38,1.92],"pads":[{"pad":"1","at":[-0.935,0],"size":[1,1.42]},{"pad":"2","at":[0.935,0],"size":[1,1.42]}]}}
```

## More argument examples

- find parts:
  `{"words": "led 0805"}`
- its pins, pads and size:
  `{"action": "show", "part": "LED 0805"}`
- the packages that can be made from sizes:
  `{"action": "families"}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
