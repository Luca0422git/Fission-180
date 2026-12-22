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

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## More argument examples

- every small part:
  `{"max_size": 25}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
