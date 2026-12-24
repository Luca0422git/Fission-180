# `electronics_export`: Manufacturing Files

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > MANUFACTURING > Export. Category: Electronics. Writes files. Needs an open design.

## What it does

Write an electronics design's files into a folder: gerber (the copper, mask, silkscreen and outline layers with the drill files: what a board maker needs; zip true packs them into the one file most makers take), bom (the parts list, CSV), positions (where a machine puts the parts, CSV), drawing (both sides in real size, PDF, to print and lay the parts on), kicad (the whole project as KiCad files). Left out: gerber, bom, positions, drawing. The answer names every file. A board with errors is written all the same and the answer says so: run electronics_check first.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `folder` (required) | string |  |  |  | where (a full path; made when it is not there) |
| `what` | array of strings |  |  | at least 1 item(s), at most 5 item(s) | the files |
| `maker` | `any` \| `jlcpcb` \| `pcbway` \| `seeed` |  | `"any"` |  | whose columns the two lists get |
| `zip` | boolean |  | `false` |  | also one .zip for the board maker |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence, then JSON with: `folder`, `files`, `order_form`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: folder is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: everything a board maker asks for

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
{"tool": "electronics_export", "args": {"folder": "/home/me/fission180/lamp", "zip": true}}
```

The answer:

```text
The files are written.
{"folder":"/home/me/fission180/lamp",
"files":["Lamp-F_Cu.gtl","Lamp-B_Cu.gbl","Lamp-F_Paste.gtp","Lamp-B_Paste.gbp","Lamp-F_Silkscreen.gto","Lamp-B_Silkscreen.gbo","Lamp-F_Mask.gts","Lamp-B_Mask.gbs","Lamp-Edge_Cuts.gm1","Lamp-job.gbrjob","Lamp-PTH.drl","Lamp-NPTH.drl","Lamp-bom.csv","Lamp-all-pos.csv","Lamp-drawing.pdf","Lamp-gerbers.zip"],
"order_form":{"Size":"30 mm x 20 mm",
"Copper layers":"2",
"Thickness":"1.6 mm",
"Copper":"35 um",
"Narrowest track":"0.25 mm",
"Smallest gap":"0.5 mm",
"Smallest drill":"0.3 mm",
"Narrowest ring of a via":"0.15 mm",
"Holes":"3 (3 plated, 0 not plated)",
"Parts to place":"3 on the front, 0 on the back"}}
```

## More argument examples

- everything to order the board and its parts:
  `{"folder": "~/boards/lamp", "zip": true}`
- the same for one maker's order page:
  `{"folder": "~/boards/lamp", "maker": "jlcpcb", "zip": true}`
- as a KiCad project:
  `{"folder": "~/boards/lamp/kicad", "what": ["kicad"]}`

## See also

- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
