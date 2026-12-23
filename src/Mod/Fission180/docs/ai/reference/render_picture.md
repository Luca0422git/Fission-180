# `render_picture`: Render

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: RENDER > RENDER > Render. Category: Render. Writes files. Needs an open design.

## What it does

Make a photo-like picture of the visible bodies with their appearances (path-traced on the person's computer: light, shadow, glass, metal) and save it as a PNG or JPEG file: for showing a design, not for checking it (render is quick and exact for that). Set appearances first (appearance), then the light (scene_settings). view: window (what the 3D view shows; the default with the window), or a standard view that fits the design (iso, front...), or direction [x, y, z] where the camera stands. width in pixels (default 1280), height (default: by the scene's aspect), quality draft (seconds) | standard | final (minutes when it is big). transparent: nothing but the design. Answers the file, its size, the time it took and a small copy of the picture to look at. A file that exists is not replaced unless overwrite is true. Refused with the reason where Fission 180 has no renderer.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `path` (required) | string |  |  |  | the picture file to write (a full path, .png or .jpg) |
| `view` | `window` \| `iso` \| `front` \| `back` \| `top` \| `bottom` \| `left` \| `right` |  |  |  | where the camera stands |
| `direction` | array of 3 numbers |  |  |  | [x, y, z] where the camera looks from (instead of view) |
| `up` | array of 3 numbers |  |  |  | [x, y, z] the picture's up (default: Z) |
| `zoom` | number |  |  | >= 0.05, <= 50 | closer than what fits the design (2: twice) |
| `width` | integer |  | `1280` | >= 16, <= 8000 | pixels |
| `height` | integer |  |  | >= 16, <= 8000 | pixels (default: by the aspect) |
| `quality` | `draft` \| `standard` \| `final` |  | `"standard"` |  | how clean the picture is |
| `transparent` | boolean |  | `false` |  | leave the background out |
| `timeout` | integer |  | `900` | >= 5, <= 7200 | stop after this many seconds |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence, then JSON with: `file`, `width`, `height`, `quality`, `seconds`, `bodies`, `triangles`, `scene`, and the picture as a PNG image. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: path is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a first look at the plate, from the front right and above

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
{"tool": "render_picture", "args": {"path": "/home/me/fission180/plate.png", "view": "iso", "width": 640, "height": 480, "quality": "draft"}}
```

The answer:

```text
Rendered /home/me/fission180/plate.png: 640 x 480 pixels in 20.7 s.
{"file":"/home/me/fission180/plate.png",
"width":640,
"height":480,
"quality":"draft",
"seconds":20.7,
"bodies":["Body1"],
"triangles":300,
"scene":{"environment":"studio",
"rotation":0,
"brightness":100,
"background":"color",
"color":"#ffffff",
"ground":true,
"reflections":false,
"camera":"view",
"focal_length":50,
"exposure":0,
"blur":false,
"f_number":5.6,
"focus":[],
"aspect":"view",
"relief":true,
"lamps":[],
"picture":""}}
```

With it, the picture itself: a 640 x 480 PNG (MCP image content).

## More argument examples

- the design as the window shows it:
  `{"path": "~/pictures/bracket.png"}`
- a quick look:
  `{"path": "~/pictures/bracket.png", "view": "iso", "quality": "draft", "width": 640}`
- a big, clean picture from the front right:
  `{"path": "~/pictures/hero.png", "direction": [1, -2, 0.7], "width": 3840, "quality": "final"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
