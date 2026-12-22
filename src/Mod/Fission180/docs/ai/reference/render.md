# `render`: Render

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: File > Capture Image (returned to the AI as a picture). Category: View. Read-only. Needs an open design.

## What it does

Take a picture of the design and get the image itself (PNG), to look at what was built. view: iso (default: from front, right and top, as Fusion's Home view), front, back, top, bottom, left or right; or direction [x, y, z]: where the camera looks from. fit (default true) frames the whole design. highlight: {faces: selector, edges: selector, of: step id} marks those faces / edges in orange (check what a selector picks before using it). renderer: window (Fission 180's own 3D view, as the person sees it), software (a simple picture of the solids drawn by Fission 180 itself: works without the window), auto (default: the window when there is one). of: draw one body, step or rebuild reference alone, also a hidden one. section {plane, offset}: cut the solids open there and look inside (walls, bores, pockets). Numbers from inspect_design / query_geometry are more exact than a picture: use both.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `view` | `iso` \| `front` \| `back` \| `top` \| `bottom` \| `left` \| `right` |  | `"iso"` |  |  |
| `direction` | array of 3 numbers |  |  |  | where the camera looks from |
| `width` | integer |  | `640` | >= 64, <= 2048 | pixels |
| `height` | integer |  | `480` | >= 64, <= 2048 | pixels |
| `fit` | boolean |  | `true` |  | frame the whole design |
| `highlight` | object |  |  |  | faces / edges to mark in orange |
| `highlight.faces` | object |  |  |  | the faces to mark (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `highlight.edges` | object |  |  |  | the edges to mark (an edge selector: filters type, parallel, radius, on_faces, not_on_faces, at, all, count, any_of; see get_help topic selectors). Give count. |
| `highlight.of` | string |  |  |  | the body or step they belong to (default: the body worked on) |
| `edges` | boolean |  | `true` |  | draw the edges (software renderer) |
| `section` | object |  |  |  | cut open by this plane: the half toward the camera is left out |
| `section.plane` (required) | `XY` \| `XZ` \| `YZ` |  |  |  |  |
| `section.offset` | number or string |  |  |  | where along z / y / x (mm); default 0 |
| `of` | string |  |  |  | draw only this body, step or rebuild reference, hidden or not |
| `renderer` | `auto` \| `window` \| `software` |  | `"auto"` |  |  |
| `look` | object |  |  |  | as display_settings, this picture only |
| `look.visual_style` | string |  |  |  |  |
| `look.environment` | string |  |  |  |  |
| `look.effects` | array of strings |  |  |  |  |

## Answer

A plain sentence, and the picture as a PNG image. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: an iso picture with the hole marked in orange

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [30, 20, 4]}]}},
  {"tool": "hole", "args": {"sketch": "Sketch2", "diameter": 8, "through_all": true}}
]
```

The call:

```json
{"tool": "render", "args": {"width": 400, "height": 300, "highlight": {"faces": {"type": "cylinder"}}}}
```

The answer:

```text
A 400 x 300 picture of Example (iso view, software renderer); in orange: 1 faces of body Body; 1 pixel = 0.2009 mm.
```

With it, the picture itself: a 400 x 300 PNG (MCP image content).

## More argument examples

- an iso picture of the whole design, 640 x 480:
  `{}`
- from the top, the round faces (holes) in orange:
  `{"view": "top", "highlight": {"faces": {"type": "cylinder"}}}`
- a quick small picture:
  `{"renderer": "software", "width": 400, "height": 300}`

## See also

- Recipe: [L bracket with mounting holes](fission180://docs/recipes/bracket.md)
- Recipe: [one-part cover with screw posts](fission180://docs/recipes/one-part-cover.md)
- Recipe: [revolved knob with grip grooves](fission180://docs/recipes/revolved-knob.md)
- Recipe: [curved panel from a surface patch](fission180://docs/recipes/surface-patch.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
