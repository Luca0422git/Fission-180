# `canvas_render`: In-canvas Render

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: RENDER > IN-CANVAS RENDER > In-canvas Render. Category: Render. Writes files. Needs an open design, the Fission 180 window.

## What it does

The photo-like picture in the window's 3D view itself, finer from second to second, as the person sees it: for trying light, colors and views together. action start (default) shows RENDER and begins (or goes on), pause, resume, stop, status, save (path: a PNG or JPEG file of what shows). It starts again by itself after set_view, appearance, scene_settings or a change of the design. light_paths: wait until the picture has so many per pixel (48 is as fine as Draft, 160 Standard, 640 Final; start and save wait for 32 by default, 0: do not wait), at most timeout seconds. Answers the state, the light paths and a small copy of the picture. For a picture of a given size, or without a window: render_picture.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `action` | `start` \| `status` \| `pause` \| `resume` \| `save` \| `stop` |  | `"start"` |  | what to do |
| `light_paths` | integer |  |  | >= 0, <= 640 | wait for this fineness |
| `timeout` | integer |  | `120` | >= 1, <= 3600 | wait at most this many seconds |
| `path` | string |  |  |  | save: the picture file to write (a full path, .png or .jpg) |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence, then JSON with: `state`, `light_paths`, `of`, `fineness`, `seconds`, `scene`, and the picture as a PNG image. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Without the Fission 180 window: `This needs the Fission 180 window, and Fission 180 is running without one (headless / command line).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a first look at the picture in the 3D view (needs the Fission 180 window)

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
{"tool": "canvas_render", "args": {"action": "start", "light_paths": 4}}
```

The answer:

```text
Rendering  0:28   4 of 640 light paths, rough
{"state":"rendering",
"light_paths":4,
"of":640,
"fineness":"rough",
"seconds":28.1,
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

With it, the picture itself: a 600 x 273 PNG (MCP image content).

## More argument examples

- show the picture in the 3D view:
  `{}`
- wait until it is as fine as Standard:
  `{"action": "status", "light_paths": 160}`
- keep what shows:
  `{"action": "save", "path": "~/pictures/view.png"}`
- the ordinary view again:
  `{"action": "stop"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
