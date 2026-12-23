# `scene_settings`: Scene Settings

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: RENDER > SETUP > Scene Settings. Category: Render. Changes the design (one undo step). Its undo step is named like "AI: Scene Settings". Needs an open design.

## What it does

Read or change what is around the design in its photo-like pictures (render_picture), saved in the design: environment (the light: studio softboxes, even white, strips of light tubes, dark studio, sunny day, overcast, evening sun; picture: the design's own, given with picture: a .hdr, .exr, panorama or photo, which is kept in the design), rotation (degrees the light is turned about the vertical, counter-clockwise from above), brightness (percent), background (color: one color; environment: the surroundings are seen), color, ground (the design stands on a floor that shows its shadow), reflections (the floor mirrors it), relief (the patterns of wood, knurl, carbon, leather... are real heights in millimetres, on by default; off: colors only), camera (view: as the 3D view; orthographic; perspective with focal_length in mm on a 36 x 24 mm picture), exposure (stops: +1 is twice as bright), blur (depth of field: what is not as far away as focus, a point [x, y, z] mm of the design, is blurred, by a real lens of f_number: 2 much, 16 little), aspect (the picture's shape). Lamps: render_lamp. Without arguments it only reads. Answers every setting.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `environment` | `studio` \| `even` \| `strips` \| `dark` \| `day` \| `overcast` \| `evening` \| `picture` |  |  |  | the light around the design |
| `picture` | string |  |  |  | a picture file (full path) as the design's surroundings: light and background |
| `rotation` | number | deg |  | >= -360, <= 360 | degrees the light is turned |
| `brightness` | number |  |  | >= 0, <= 1000 | percent of the light's normal strength |
| `background` | `color` \| `environment` |  |  |  | what is seen behind the design |
| `color` | string |  |  |  | the background color, "#rrggbb" |
| `ground` | boolean |  |  |  | a floor with the design's shadow |
| `reflections` | boolean |  |  |  | the floor mirrors the design |
| `relief` | boolean |  |  |  | wood, knurl, carbon, leather, brushed metal have real heights |
| `camera` | `view` \| `orthographic` \| `perspective` |  |  |  | the kind of camera |
| `focal_length` | number or string |  |  | >= 10, <= 500 | mm, for the perspective camera |
| `exposure` | number |  |  | >= -10, <= 10 | stops |
| `blur` | boolean |  |  |  | depth of field |
| `focus` | array of 3 numbers | mm |  |  | [x, y, z] mm: what is sharp (default: the design's middle) |
| `f_number` | number |  |  | >= 0.5, <= 1000 | the lens' opening: small numbers blur more |
| `aspect` | `view` \| `16:9` \| `3:2` \| `4:3` \| `1:1` \| `3:4` \| `2:3` \| `9:16` |  |  |  | the picture's shape (view: as the 3D view) |
| `reset` | boolean |  | `false` |  | put every setting back to its default |

## Answer

A plain sentence, then JSON with: `environment`, `rotation`, `brightness`, `background`, `color`, `ground`, `reflections`, `camera`, `focal_length`, `exposure`, `blur`, `f_number`, `focus`, `aspect`, `relief`, `lamps`, `picture`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: sunlight, turned 40 degrees, seen through a long lens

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
{"tool": "scene_settings", "args": {"environment": "day", "rotation": 40, "camera": "perspective", "focal_length": 85}}
```

The answer:

```text
Done: environment, rotation, camera, focal_length changed.
{"environment":"day",
"rotation":40,
"brightness":100,
"background":"color",
"color":"#ffffff",
"ground":true,
"reflections":false,
"camera":"perspective",
"focal_length":85,
"exposure":0,
"blur":false,
"f_number":5.6,
"focus":[],
"aspect":"view",
"relief":true,
"lamps":[],
"picture":""}
```

## More argument examples

- sunlight from the side:
  `{"environment": "day", "rotation": 40}`
- on a polished dark floor:
  `{"background": "color", "color": "#20242c", "ground": true, "reflections": true}`
- a wide lens:
  `{"camera": "perspective", "focal_length": 35, "aspect": "16:9"}`
- one place sharp, the rest soft:
  `{"blur": true, "focus": [0, 0, 20], "f_number": 2.8}`
- a room of one's own:
  `{"picture": "~/pictures/workshop.hdr", "rotation": 90, "background": "environment"}`
- read the settings:
  `{}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
