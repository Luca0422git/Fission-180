# `find_bodies`: Find bodies

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SELECT > Select by Size, Select by Boundary. Category: Inspect and measure. Read-only. Needs an open design.

## What it does

The shown bodies of a size (mm, between opposite corners of their box) and / or wholly inside a box, smallest first: the screws of an imported assembly, say. Their ids fit show_hide, move_to_component, delete.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `min_size` | number or string |  |  |  | at least this size (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `max_size` | number or string |  |  |  | at most this size (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `inside` | array of 6 numbers |  |  |  | a box: x, y, z of one corner, then of the opposite one |

## Answer

A plain sentence, then JSON with: `count`, `bodies`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: every body smaller than 50 mm, corner to corner: the wheel, not the base

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "new_component", "args": {"label": "Base"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [-30, -30, 30, 30]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "new_component", "args": {"label": "Wheel"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 20, "geometry": [{"circle": [0, 0, 15]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch2", "distance": 5}}
]
```

The call:

```json
{"tool": "find_bodies", "args": {"max_size": 50}}
```

The answer:

```text
{"count":1,"bodies":[{"id":"Body002","label":"Body1","size_mm":42.72,"component":"Wheel"}]}
```

## More argument examples

- every small part:
  `{"max_size": 25}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
