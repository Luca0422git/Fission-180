# `electronics_part`: Edit Own Part

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > LIBRARY > Create, Symbol, Footprint, Package, Connect. Category: Electronics. Changes the design (one undo step). Its undo step is named like "AI: Library: copy, set". Needs an open design.

## What it does

Change the electronic parts of a design's own, by a list of operations: one undo step, all or none. Fission 180's own parts never change: copy one first (copy: part, name). A part that is not there at all: electronics_library make. set: description, category, value, prefix (R, U), datasheet, checked_with (where its sizes and pins are from), license and source (what the maker or the person said, never a guess), fields {Manufacturer, MPN...}. pins: the symbol's pins; the box draws itself; keep: the ones that are there stay. package: a package {family, sizes} made from sizes, or a footprint that is there. pads: pads by hand (replace: instead of the ones there). outline: the body [across, down] round the middle of the pads, with silkscreen and courtyard. draw_symbol, draw_footprint: a line, rectangle, circle, arc, polygon (shape) or a text at points, on the symbol or the silkscreen (replace: instead of what is drawn there). connect: pads {pin: [pads]}, or by_name: pins to pads called as their number or name. model: the 3D shape: file (STEP) or body of this design (z up), kept in the design; at [x, y, z] mm and turn [x, y, z] degrees move it on the pads; none takes it away. spice: device (R, C, L, D, Q, M, J, X), its pins in the model's order, model, card. variant: the same symbol, another package to come. update: the placed ones (parts; all without) take what the library has now, and all without parts take in what is new in the libraries on this computer first; without it they stay as they were placed. rename, delete (also a symbol or a footprint that no part uses). Pads: mm, x right, y up. The answer says for each part whether it can be placed and what is still open.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `ops` (required) | array of objects |  |  | at least 1 item(s), at most 200 item(s) | the operations, in order |
| `design` | string |  |  |  | with several: its name |

## Answer

A plain sentence, then JSON with: `parts`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: ops is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a copy of one of Fission 180's own parts, with a maker's number; then electronics_schematic places it by this name

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}}
]
```

The call:

```json
{"tool": "electronics_part", "args": {"ops": [{"do": "copy", "part": "LED 0805", "name": "Status LED"}, {"do": "set", "part": "Status LED", "value": "Green", "fields": {"Manufacturer": "Example", "MPN": "EX-0805-G"}}]}}
```

The answer:

```text
Lamp: its library is changed (one undo step).
{"parts":[{"part":"Status LED","pins":2,"pads":2,"model":true,"license":"LGPL-2.1-or-later, free to use in your own designs","source":"copy of Fission 180's own LED 0805","can_be_placed":true}]}
```

## More argument examples

- a copy to change:
  `{"ops": [{"do": "copy", "part": "LED 0805", "name": "Status LED"}, {"do": "set", "part": "Status LED", "value": "Green"}]}`
- its 3D shape a little higher:
  `{"ops": [{"do": "model", "part": "Status LED", "at": [0, 0, 0.1]}]}`
- a text on its silkscreen:
  `{"ops": [{"do": "draw_footprint", "part": "Status LED", "text": "ST", "points": [[0, 2]]}]}`
- the placed parts take what the libraries have now:
  `{"ops": [{"do": "update"}]}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
