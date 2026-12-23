# `render_lamp`: Lamps

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: RENDER > SETUP > Lamps. Category: Render. Changes the design (one undo step). Its undo step is named like "AI: Lamps". Needs an open design.

## What it does

Lamps placed in the scene of the design's photo-like pictures, besides scene_settings' environment (turn that down with its brightness, or use environment dark, to see them well). action add, change, remove, list (default). kind box (a soft box: width x height, soft shadows) or spot (a cone of angle degrees from a lamp size mm across). at: the point of the design it is aimed at; it stands distance mm from there, azimuth degrees from the design's front to the right (90: right side, 180: behind) and elevation degrees above the horizon. brightness in percent where it is aimed: 100 alone makes white paper white. What add is not given fits the design. Lengths in mm. The lamps are not in the picture themselves, only their light and their reflections. Answers all lamps.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `action` | `list` \| `add` \| `change` \| `remove` |  | `"list"` |  | what to do |
| `name` | string |  |  |  | which lamp (add: its name) |
| `rename` | string |  |  |  | change: its new name |
| `kind` | `box` \| `spot` |  |  |  | soft box or spot |
| `at` | array of 3 numbers | mm |  |  | [x, y, z] mm: what it is aimed at |
| `azimuth` | number | deg |  | >= -360, <= 360 | degrees from the front to the right |
| `elevation` | number | deg |  | >= -90, <= 90 | degrees above the horizon |
| `distance` | number or string |  |  | >= 0.01, <= 1e+06 | mm from that point |
| `width` | number or string |  |  | >= 0.01, <= 1e+06 | mm, a soft box |
| `height` | number or string |  |  | >= 0.01, <= 1e+06 | mm, a soft box |
| `size` | number or string |  |  | >= 0.01, <= 1e+06 | mm across, a spot's lamp |
| `angle` | number | deg |  | >= 1, <= 170 | degrees, a spot's cone |
| `brightness` | number |  |  | >= 0, <= 10000 | percent, where it is aimed |
| `color` | string |  |  |  | "#rrggbb" |
| `on` | boolean |  |  |  | off: kept, but dark |

## Answer

A plain sentence, then JSON with: `lamps`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a spot from the right, half as bright again as white paper needs

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [10, 20, 5]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch2", "distance": 5}}
]
```

The call:

```json
{"tool": "render_lamp", "args": {"action": "add", "kind": "spot", "azimuth": 60, "elevation": 35, "angle": 30, "brightness": 150}}
```

The answer:

```text
Added Spot.
{"lamps":[{"name":"Spot","kind":"spot","at":[30,20,7.5],"azimuth":60,"elevation":35,"distance":130,"width":59,"height":59,"size":5.5,"angle":30,"brightness":150,"color":"#ffffff","on":true}]}
```

## More argument examples

- a soft box, front left:
  `{"action": "add", "kind": "box", "azimuth": -45, "elevation": 40}`
- a spot on one place:
  `{"action": "add", "kind": "spot", "at": [0, 0, 20], "angle": 25, "brightness": 200}`
- warmer and weaker:
  `{"action": "change", "name": "Spot", "color": "#ffd9a0", "brightness": 60}`
- list them:
  `{}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
