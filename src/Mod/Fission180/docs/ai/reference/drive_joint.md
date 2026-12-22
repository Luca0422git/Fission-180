# `drive_joint`: Drive joint

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ASSEMBLE > Drive Joints. Category: Assemble. Changes the design (one undo step). Its undo step is named like "AI: Drive joint Joint". Needs an open design.

## What it does

Put a joint at an angle (degrees) and / or slide distance (mm), within its limits (edit_joint sets them); what hangs on it follows. Answers where the joint stands, which components moved and how far, the other joints that turned with it and, with interference true, which parts overlap there. lock: true holds it where it stands then (nothing moves it), false frees it first.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `joint` (required) | string |  |  |  | the joint |
| `angle` | number | deg |  |  | (degrees) |
| `slide` | number or string |  |  |  | (mm) |
| `lock` | boolean |  |  |  |  |
| `interference` | boolean |  | `false` |  | also answer which parts overlap there, and at three places on the way |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: joint is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: turn the joint 45 degrees (the joint is made first)

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "new_component", "args": {"label": "Base"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [-30, -30, 30, 30]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "new_component", "args": {"label": "Wheel"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 20, "geometry": [{"circle": [0, 0, 15]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch2", "distance": 5}},
  {"tool": "joint", "args": {"type": "revolute", "first": {"component": "Wheel", "face": {"normal": [0, 0, -1], "count": 1}, "snap": "centre"}, "second": {"component": "Base", "face": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}, "snap": "centre"}}}
]
```

The call:

```json
{"tool": "drive_joint", "args": {"joint": "Joint", "angle": 45}}
```

The answer:

```text
Done: Revolute 1 at angle 45 degrees (was 0). Moved: Wheel turned 45 degrees about [0, 0, 1]. Bodies now: Body1 of Base: 36000 mm3, 60 x 60 x 10 mm from (-30, -30, 0); Body1 of Wheel: 3534.29 mm3, 30 x 30 x 5 mm from (-15, -15, 10).
```

## More argument examples

- turn the first joint (id Joint) to 45 degrees:
  `{"joint": "Joint", "angle": 45}`

## See also

- Recipe: [a real hinge (knuckles, pin, play), on a lid that swings open](fission180://docs/recipes/hinge-with-pin.md)
- Recipe: [an assembly that moves (hinge, linked slider, stop)](fission180://docs/recipes/hinged-assembly.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
