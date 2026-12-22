# `run_steps`: Run several steps

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: Several commands in a row, as one Undo step. Category: Timeline (history). Changes the design (one undo step). Its undo step is named like "AI: Plate with a hole". Needs nothing.

## What it does

Run several tools in one call, in order, as one Undo step: the way to build a part you have planned (sketch, extrude, holes, fillets, then check_design and render). steps: [{"tool": "extrude", "args": {...}}, ...], the same tools and arguments as single calls. Refer to an earlier step by the name you gave it, by the id it will get, or by "$2" (what step 2 made). All arguments are checked before anything runs. A step that fails stops the run: the steps before it stand, and the answer says which one failed and why, so give only the rest again (on_error "undo": take everything back). Each step answers with its id and any warning; the bodies are told once, at the end. Not in it: tools that delete, undo, redo, questions and help. Several renders give several pictures (the last 4).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `steps` (required) | array of objects |  |  | at least 1 item(s), at most 60 item(s) | the calls, in order |
| `name` | string |  |  |  | what this builds (the Undo step's name) |
| `on_error` | `stop` \| `undo` |  | `"stop"` |  |  |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: steps is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a plate, its hole and rounded corners in one call and one Undo step

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "run_steps", "args": {"name": "Plate with a hole", "steps": [{"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}], "name": "Plate outline"}}, {"tool": "extrude", "args": {"profile": "Plate outline", "distance": 10, "name": "Plate"}}, {"tool": "hole", "args": {"face": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}, "at": [30, 20, 10], "diameter": 8, "through_all": true}}, {"tool": "fillet", "args": {"edges": {"parallel": [0, 0, 1], "count": 4}, "radius": 5}}]}}
```

The answer:

```text
Done: all 4 steps. Bodies now: Plate: 23282.7 mm3, 60 x 40 x 10 mm from (0, 0, 0).
1. Sketch1 (Plate outline) = Sketch on XY: 1 closed area. Dimensions: g0.width 60, g0.height 40; at 0: g0.x, g0.y. Fully locked: nothing can be dragged.
2. Extrude1 = Extrude 10 mm.
3. Hole1 = Hole 8 mm: 1 hole, 8 mm across, through. It takes away x 26 to 34, y 16 to 24, z 0 to 10.
4. Fillet1 = Fillet 5 mm: 4 edges, radius 5 mm, at x 0 to 60, y 0 to 40, z 0 to 10.
```

## More argument examples

- a plate, its hole and rounded corners, with a picture, in one call:
  `{"name": "Plate with a hole", "steps": [{"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}], "name": "Plate outline"}}, {"tool": "extrude", "args": {"profile": "Plate outline", "distance": 8, "name": "Plate"}}, {"tool": "hole", "args": {"face": {"normal": [0, 0, 1], "count": 1}, "at": [30, 20, 8], "diameter": 6, "through_all": true}}, {"tool": "fillet", "args": {"edges": {"parallel": [0, 0, 1], "count": 4}, "radius": 5}}, {"tool": "render", "args": {}}]}`

## See also

- Recipe: [a real hinge (knuckles, pin, play), on a lid that swings open](fission180://docs/recipes/hinge-with-pin.md)
- Recipe: [one-part cover with screw posts](fission180://docs/recipes/one-part-cover.md)
- Recipe: [pen cup for the 3D printer](fission180://docs/recipes/pen-cup.md)
- Recipe: [flat plate with a hole in every corner](fission180://docs/recipes/plate-corner-holes.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
