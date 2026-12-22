# `joint`: Joint

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ASSEMBLE > Joint (J). Category: Assemble. Changes the design (one undo step). Its undo step is named like "AI: Joint (revolute)". Needs an open design.

## What it does

Fusion's Joint: the first component moves so that its snap point meets the second's. type rigid | revolute | slider | cylindrical | pinslot | planar | ball; first / second: {component, face | edge | vertex | joint_origin, snap, point}: the element is found on that component with a selector, snap picks which of its snap points (centre of a circle or face, vertex, midpoint...). Parts already in place: as_built_joint. offset x / y / z (mm), angle (degrees), flip; rotate / slide: the motion axis x | y | z; limits: how far it moves. Selectors, vertex and point are in design coordinates, as inspect_design gives them (a query_geometry ref works too). Answers where the component went and whether the joint holds.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `type` | `rigid` \| `revolute` \| `slider` \| `cylindrical` \| `pinslot` \| `planar` \| `ball` |  | `"rigid"` |  |  |
| `first` (required) | object |  |  |  | a component and an element of it with a snap point |
| `first.component` (required) | string |  |  |  | the component or body this side is on (a step in it works) |
| `first.face` | object |  |  |  | the face clicked (on that component) (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `first.edge` | object |  |  |  | the edge clicked (an edge selector: filters type, parallel, radius, on_faces, not_on_faces, at, all, count, any_of; see get_help topic selectors). Give count. |
| `first.vertex` | array of 3 numbers |  |  |  | the corner clicked |
| `first.snap` | `centre` \| `vertex` \| `midpoint` \| `circle` \| `point` \| `origin` |  |  |  | which snap point of the element (default: the nearest to point, else its centre) |
| `first.point` | array of 3 numbers | mm |  |  | where on the element (design coordinates) |
| `first.joint_origin` | string |  |  |  | a joint origin (joint_origin) instead of an element |
| `second` (required) | object |  |  |  | a component and an element of it with a snap point |
| `second.component` (required) | string |  |  |  | the component or body this side is on (a step in it works) |
| `second.face` | object |  |  |  | the face clicked (on that component) (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `second.edge` | object |  |  |  | the edge clicked (an edge selector: filters type, parallel, radius, on_faces, not_on_faces, at, all, count, any_of; see get_help topic selectors). Give count. |
| `second.vertex` | array of 3 numbers |  |  |  | the corner clicked |
| `second.snap` | `centre` \| `vertex` \| `midpoint` \| `circle` \| `point` \| `origin` |  |  |  | which snap point of the element (default: the nearest to point, else its centre) |
| `second.point` | array of 3 numbers | mm |  |  | where on the element (design coordinates) |
| `second.joint_origin` | string |  |  |  | a joint origin (joint_origin) instead of an element |
| `offset` | array of 3 number or strings |  |  |  | [x, y, z] offset of the joint origin (mm) |
| `angle` | number | deg | `0` |  | (degrees) |
| `flip` | boolean |  | `false` |  |  |
| `rotate` | `x` \| `y` \| `z` |  |  |  | the rotation axis |
| `slide` | `x` \| `y` \| `z` |  |  |  | the slide axis |
| `limits` | object |  |  |  | how far it may move: {"angle": {"min": 0, "max": 180}} |
| `limits.angle` | object |  |  |  | how far it turns |
| `limits.slide` | object |  |  |  | how far it slides |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: first is missing; second is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the wheel sits on the base and turns about the joint's axis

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
{"tool": "joint", "args": {"type": "revolute", "first": {"component": "Wheel", "face": {"normal": [0, 0, -1], "count": 1}, "snap": "centre"}, "second": {"component": "Base", "face": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}, "snap": "centre"}}}
```

The answer:

```text
Done: revolute joint between Wheel and Base. Its id is 'Joint'. Moved: Wheel (now at [0, 0, -10]). It holds. A positive angle turns Wheel about [0, 0, 1]. Offset x, y, z move Wheel towards +X; +Y; +Z. The person can drag Wheel in the view.
```

## More argument examples

- the wheel turns on the axle:
  `{"type": "revolute", "first": {"component": "Wheel", "face": {"type": "cylinder", "count": 1}, "snap": "circle"}, "second": {"component": "Axle", "face": {"type": "cylinder", "count": 1}, "snap": "circle"}}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
