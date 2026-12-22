# `check_print`: Check for 3D printing

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: Fission 180's own check (Fusion shows overhangs when it slices). Category: Inspect and measure. Read-only. Needs a solid body.

## What it does

Can the bodies be 3D printed as they stand: which faces need support (they look down and lie flatter than angle from upright), which way up needs the least, how much stands on the bed, walls thinner than min_wall, separate pieces and closed hollows. up: the direction that points up on the printer. Small round holes on their side print by themselves and are not counted. Changes nothing.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `bodies` | array of strings |  |  | at least 1 item(s) | only these bodies (default: all) |
| `up` | array of 3 numbers |  |  |  | what points up on the printer (default [0, 0, 1]) |
| `angle` | number | deg | `45` | >= 0, <= 80 | degrees from upright that print without support |
| `min_wall` | number or string |  | `0.8` | > 0 | mm |

## Answer

A plain sentence, then JSON with: `bodies`. The example below shows a real one.

## Errors

- Without a solid body: `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: printed on its side: what needs support

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [30, 20, 4]}]}},
  {"tool": "hole", "args": {"sketch": "Sketch2", "diameter": 8, "through_all": true}}
]
```

The call:

```json
{"tool": "check_print", "args": {"up": [1, 0, 0]}}
```

The answer:

```text
Body1: prints as it stands without support; no wall under 0.8 mm.
{"bodies":[{"id":"Body","label":"Body1","supports_mm2":0,"stands_on_mm2":400}]}
```

## More argument examples

- what needs support, and which way up is best:
  `{}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
