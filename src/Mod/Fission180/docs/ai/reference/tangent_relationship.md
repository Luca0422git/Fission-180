# `tangent_relationship`: Tangent relationship

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ASSEMBLE > Tangent Relationship. Category: Assemble. Changes the design (one undo step). Its undo step is named like "AI: Tangent relationship". Needs an open design.

## What it does

Keep a face of one component touching a face of another while they move (Fusion's Tangent Relationship): a flat follower on a cam, a roller on a ramp. first and second: {component, face} as in joint. The first component comes to touch the second; faces that run on tangentially from the picked one count too. flip: on the other side of the face. Give the cam a revolute joint and the follower a slider joint first, then drive_joint the cam and check where the follower stands.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `first` (required) | object |  |  |  | the component (or body) and its face |
| `first.component` (required) | string |  |  |  | the component or body this side is on (a step in it works) |
| `first.face` (required) | object |  |  |  | the face clicked (on that component) (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `first.point` | array of 3 numbers | mm |  |  | where on the element (design coordinates) |
| `second` (required) | object |  |  |  | the component (or body) and its face |
| `second.component` (required) | string |  |  |  | the component or body this side is on (a step in it works) |
| `second.face` (required) | object |  |  |  | the face clicked (on that component) (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `second.point` | array of 3 numbers | mm |  |  | where on the element (design coordinates) |
| `flip` | boolean |  | `false` |  | the other side of the face |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: first is missing; second is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the follower rides on the cam: drive_joint the cam and it goes up and down

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "new_component", "args": {"label": "Base"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [-40, -40, 40, 40]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 5}},
  {"tool": "ground", "args": {"component": "Base"}},
  {"tool": "new_component", "args": {"label": "Cam"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 5, "geometry": [{"circle": [4, 0, 10]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch2", "distance": 6}},
  {"tool": "new_component", "args": {"label": "Follower"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 5, "geometry": [{"rect": [-25, 20, 25, 30]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch3", "distance": 6}},
  {"tool": "as_built_joint", "args": {"type": "revolute", "components": ["Cam", "Base"], "position": {"component": "Base", "face": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}, "snap": "centre"}}},
  {"tool": "as_built_joint", "args": {"type": "slider", "components": ["Follower", "Base"], "position": {"component": "Base", "face": {"normal": [0, 1, 0], "count": 1}, "snap": "centre"}}}
]
```

The call:

```json
{"tool": "tangent_relationship", "args": {"first": {"component": "Follower", "face": {"normal": [0, -1, 0], "count": 1}}, "second": {"component": "Cam", "face": {"type": "cylinder", "count": 1}}}}
```

The answer:

```text
Done: 'Tangent Relationship 1' (id 'Tangent'): Follower and Cam touch and stay touching. Follower at [0, -10, 0]; Cam at [0, 0, 0]. Bodies now: Body1 of Base: 32000 mm3, 80 x 80 x 5 mm from (-40, -40, 0); Body1 of Cam: 1884.96 mm3, 20 x 20 x 6 mm from (-6, -10, 5); Body1 of Follower: 3000 mm3, 50 x 10 x 6 mm from (-25, 10, 5).
```

## More argument examples

- the follower rides on the cam:
  `{"first": {"component": "Follower", "face": {"normal": [0, 0, -1], "count": 1}}, "second": {"component": "Cam", "face": {"type": "cylinder", "count": 1}}}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
