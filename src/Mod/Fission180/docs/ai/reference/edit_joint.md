# `edit_joint`: Edit joint

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: BROWSER > a joint > Edit Joint Limits / Edit Joint. Category: Assemble. Changes the design (one undo step). Its undo step is named like "AI: Edit joint Joint". Needs an open design.

## What it does

Change a joint: its limits (Fusion's Edit Joint Limits: how far it turns or slides; drive_joint and drags stop there, a joint outside goes to the nearest one, and a motion link's other joint stops with it), or a joint's offset, angle and flip (not an as-built joint's). Answers the limits, where it stands and what moved.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `joint` (required) | string |  |  |  | the joint |
| `limits` | object |  |  |  | {angle: {min, max, rest}}, slide in mm: null switches one off, {} all, one left out stays. Counted from where it was joined (0); a number or a parameter |
| `limits.angle` | object |  |  |  |  |
| `limits.slide` | object |  |  |  |  |
| `offset` | array of 3 numbers | mm |  |  | [x, y, z] offset of the joint origin (mm) |
| `angle` | number | deg |  |  | (degrees) |
| `flip` | boolean |  |  |  |  |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: joint is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## More argument examples

- the arm turns from -90 to 0 degrees:
  `{"joint": "Joint", "limits": {"angle": {"min": -90, "max": 0}}}`
- a drawer that opens 250 mm:
  `{"joint": "Joint", "limits": {"slide": {"min": 0, "max": 250}}}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
