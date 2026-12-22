# `edit_joint`: Edit joint

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: BROWSER > a joint > Edit Joint Limits / Edit Joint. Category: Assemble. Changes the design (one undo step). Its undo step is named like "AI: Edit joint Joint". Needs an open design.

## What it does

Change a joint: its limits (Fusion's Edit Joint Limits: how far it turns or slides; drive_joint and drags stop there, a joint outside goes to the nearest one, and a motion link's other joint stops with it), or a joint's offset, angle and flip (an as-built joint has no offset; its flip makes a positive angle or slide go the other way, its parts stay). Answers the limits, where it stands and what moved.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `joint` (required) | string |  |  |  | the joint |
| `limits` | object |  |  |  | {angle: {min, max, rest}}, slide in mm: null switches one off, {} all, one left out stays. Counted from where it was joined (0); a number or a parameter |
| `limits.angle` | object |  |  |  |  |
| `limits.slide` | object |  |  |  |  |
| `offset` | array of 3 number or strings |  |  |  | [x, y, z] offset of the joint origin (mm) |
| `angle` | number | deg |  |  | (degrees) |
| `flip` | boolean |  |  |  |  |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: joint is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the arm turns from -90 to 30 degrees; drive_joint and drags stop there

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "new_component", "args": {"label": "Base"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [-40, -40, 100, 40]}, {"circle": [80, 30, 2]}, {"circle": [80, -30, 2]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "ground", "args": {"component": "Base"}},
  {"tool": "new_component", "args": {"label": "Arm"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"rect": [-5, -5, 50, 5]}, {"circle": [0, 0, 3]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch2", "distance": 5}},
  {"tool": "new_component", "args": {"label": "Stop"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"rect": [20, -20, 30, -10]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch3", "distance": 5}},
  {"tool": "as_built_joint", "args": {"type": "revolute", "components": ["Arm", "Base"], "position": {"component": "Arm", "edge": {"type": "circle", "radius": 3, "at": {"axis": "z", "value": "max"}, "count": 1}, "snap": "circle"}}}
]
```

The call:

```json
{"tool": "edit_joint", "args": {"joint": "Joint", "limits": {"angle": {"min": -90, "max": 30}}}}
```

The answer:

```text
Done: Revolute 1 (revolute joint, Arm - Base): limits -90 to 30 degrees. It stands at angle 0 degrees. A positive angle turns Arm about [0, 0, 1]: from here it goes towards +Y. No component moved. The 3 bodies' sizes and places are as before.
```

## More argument examples

- the arm turns from -90 to 0 degrees:
  `{"joint": "Joint", "limits": {"angle": {"min": -90, "max": 0}}}`
- a drawer that opens 250 mm:
  `{"joint": "Joint", "limits": {"slide": {"min": 0, "max": 250}}}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
