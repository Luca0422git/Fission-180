# `design_units`: Design units

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: Browser > Document Settings > Units > Change Active Units. Category: Designs and files. Changes the open designs (not an undo step). Needs an open design.

## What it does

Change the units of the open design: what the person sees and types in every dialog, dimension and list, and what a length given as a text without a unit means. No size changes, and a number given to a tool stays millimetres. A new design: new_design's units.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `units` (required) | `mm` \| `cm` \| `m` \| `in` \| `ft` |  |  |  | the design's length units |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: units is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the open design in inches; no size changes

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}}
]
```

The call:

```json
{"tool": "design_units", "args": {"units": "in"}}
```

The answer:

```text
<<<<<<< HEAD
Example is in inches: the person reads and types that, and a length you give as a text without a unit ("1 1/2") is read in it. A number stays mm. No size changed.
=======
Example is in in: the person reads and types in; a length given as a text without a unit is in in, a number given to a tool stays millimetres. No size changed.
>>>>>>> next/two
```

## More argument examples

- the design in inches:
  `{"units": "in"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
