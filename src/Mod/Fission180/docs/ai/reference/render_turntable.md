# `render_turntable`: Turntable

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: RENDER > RENDER > Turntable. Category: Render. Writes files. Needs an open design.

## What it does

The design turning once round, as photo-like pictures: kind pictures (count of them, default 36, frame_00001.png ... in the folder path) or video (an .mp4 of count pictures at fps a second, default 6 seconds at 12). Camera, light and lamps stand still, the design turns counter-clockwise about its upright middle line. This takes long: ask with only_time first (it measures a small piece and answers the seconds, nothing is written) and tell the person. view, direction, width, height, quality, transparent: as in render_picture. Refused when it would take longer than timeout. Answers where it is, the time it took, and four of the pictures side by side.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `path` | string |  |  |  | pictures: the folder to make; video: the .mp4 file (full paths) |
| `kind` | `pictures` \| `video` |  | `"pictures"` |  | what to make |
| `count` | integer | count |  | >= 2, <= 1000 | how many pictures one turn has |
| `fps` | integer |  | `12` | >= 1, <= 120 | video: pictures a second |
| `only_time` | boolean |  | `false` |  | say how long it would take, make nothing |
| `view` | `window` \| `iso` \| `front` \| `back` \| `top` \| `bottom` \| `left` \| `right` |  |  |  | where the camera stands |
| `direction` | array of 3 numbers |  |  |  | [x, y, z] where the camera looks from (instead of view) |
| `up` | array of 3 numbers |  |  |  | [x, y, z] the picture's up (default: Z) |
| `zoom` | number |  |  | >= 0.05, <= 50 | closer than what fits the turning design (2: twice) |
| `width` | integer |  | `1280` | >= 16, <= 8000 | pixels |
| `height` | integer |  |  | >= 16, <= 8000 | pixels (default: by the aspect) |
| `quality` | `draft` \| `standard` \| `final` |  | `"standard"` |  | how clean each picture is |
| `transparent` | boolean |  | `false` |  | pictures: leave the background out |
| `timeout` | integer |  | `1800` | >= 5, <= 86400 | at most this many seconds |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence, then JSON with: `pictures`, `seconds`, `seconds_each`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: how long 36 small pictures of the plate turning would take: asked before making them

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
{"tool": "render_turntable", "args": {"only_time": true, "view": "iso", "width": 320, "height": 240, "quality": "draft"}}
```

The answer:

```text
It would take about 4 minutes.
{"pictures":36,"seconds":236.7,"seconds_each":6.57}
```

## More argument examples

- how long would it take?:
  `{"only_time": true, "view": "iso", "width": 800, "quality": "draft"}`
- 36 pictures:
  `{"path": "~/pictures/bracket-round", "view": "iso", "width": 800}`
- 3 seconds of video:
  `{"path": "~/pictures/bracket.mp4", "kind": "video", "count": 72, "fps": 24, "quality": "draft"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
