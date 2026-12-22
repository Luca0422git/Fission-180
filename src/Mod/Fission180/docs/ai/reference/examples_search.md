# `examples_search`: Search examples

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: (Fusion's sample designs, for Fission 180). Category: Help. Read-only. Needs nothing.

## What it does

Find worked examples: recipes (tested sequences of tool calls that build a common part: bracket, enclosure with lid, shaft with keyway, gear pair, flange with bolt pattern, threaded fastener, snap-fit, sheet-like part, revolved knob, lofted handle, surface patch...) and golden models (about 450 small designs in Fission 180's design-step language, each with its measured volume and size: proof of what a feature does). Filter by words (query), a tool name (tool), a design-step op (op, e.g. blend_fillet), a tag or kind (recipe or golden). Read a hit with docs_read (its uri).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `query` | string |  |  |  | words, e.g. 'counterbore hole pattern' |
| `tool` | string |  |  |  | only examples that use this tool, e.g. circular_pattern |
| `op` | string |  |  |  | only golden models with this design-step op, e.g. sf_shell |
| `tag` | string |  |  |  | only examples with this tag, e.g. fillet |
| `kind` | `all` \| `recipe` \| `golden` |  | `"all"` |  | which examples |
| `limit` | integer |  | `3` | >= 1, <= 50 | how many to answer |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: give query, tool, op, tag or kind (recipe / golden): what to look for.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: examples of a flange with holes around a circle

Starting from Fission 180 with no design open.

The call:

```json
{"tool": "examples_search", "args": {"query": "bolt circle flange", "limit": 3}}
```

The answer:

```text
3 of 160 examples, best first (docs_read with its path gives all its calls); more with limit:
- recipes/flange-bolt-pattern.md: flange with a bolt circle. A pipe flange: a 100 mm disc, 10 mm thick, with a 40 mm hub 30 mm tall, a 20 mm bore, a 3 mm fillet where the hub meets the disc, and six 9 mm bolt holes (for M8) on a. Tools: create_sketch, revolve, hole, undo, circular_pattern, query_geometry, fillet, chamfer, ...
- recipes/threaded-fastener.md: threaded fastener (hex bolt M8 x 30). A hex head bolt M8 x 30: a 13 mm across-flats head 5.3 mm high (ISO 4017), a 30 mm shank of 8 mm with a 0.8 mm chamfer at its end, and a real (modeled) M8 x 1.25 thread. Tools: create_sketch, extrude, chamfer, thread, diff_design
- golden/pattern_circ_faces_bolt_circle: Disc r40x10: the wall of a hole r4 patterned around Z, Full, 6 (Pattern Type Faces). The picked wall is closed with the top and bottom faces into the hole's cylinder, which is cut at 60 degree steps. Tools: create_sketch, extrude, circular_pattern
```

## More argument examples

- examples of a flange with a bolt pattern:
  `{"query": "bolt circle flange"}`
- recipes that use shell:
  `{"tool": "shell", "kind": "recipe"}`
- golden models of revolves:
  `{"op": "sf_revolve", "kind": "golden", "limit": 5}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
