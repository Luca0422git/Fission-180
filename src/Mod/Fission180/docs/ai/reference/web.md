# `web`: Web

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CREATE > Web. Category: Create (SOLID). Changes the design (one undo step). Its undo step is named like "AI: Web". Needs a solid body.
It builds the design step(s) `sf_rib` (the golden models' step language).

## What it does

Fusion's Web: a thin wall from open sketch curves; the web grows out of the sketch plane, always joined to the part. curves: (rules: [curves](fission180://docs/tools.md#help-curves)) thickness (mm), thickness_side symmetric | one_side (flip_side: the other side), depth_type to_next (up to the part) | depth (with depth), flip (the other direction), extend (the ends reach the part), draft_angle (deg, the sides tilt along the pull: pull XY | XZ | YZ, by default from the part to the curve; flip_pull; thickness_at bottom | top), fillet (radius where it meets the part). All lengths are in millimetres (mm) and all angles in degrees. A length may also be given as a text with its unit, as a person types it ("1 1/2 in", "3/4 in", "38 mm"); a text without a unit is in the design's units (get_design: design_units).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `curves` (required) | string or object |  |  |  | the curves |
| `thickness` | number or string |  | `2` | > 0 | wall thickness (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `thickness_side` | `symmetric` \| `one_side` |  | `"symmetric"` |  |  |
| `flip_side` | boolean |  | `false` |  |  |
| `depth_type` | `to_next` \| `depth` |  | `"to_next"` |  |  |
| `depth` | number or string |  |  | > 0 | depth (mm), depth_type depth A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `flip` | boolean |  | `false` |  |  |
| `extend` | boolean |  | `true` |  |  |
| `draft_angle` | number |  | `0` | >= 0, <= 30 | draft of the sides (deg) |
| `pull` | `XY` \| `XZ` \| `YZ` |  |  |  | pull direction: an origin plane |
| `flip_pull` | boolean |  | `false` |  |  |
| `thickness_at` | `bottom` \| `top` |  | `"bottom"` |  |  |
| `fillet` | number or string |  | `0` | >= 0 | fillet radius where it meets the part (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `name` | string |  |  |  | a descriptive name for the new body (several: numbered), e.g. "Base plate" (required in effect: unnamed bodies and sketches must be renamed before the next change) |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Without a solid body: `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Called without arguments, the arguments are refused before anything runs: `Not done: curves is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.

## Example 1: a 2 mm wall across the tray

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 20}},
  {"tool": "shell", "args": {"faces": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}, "thickness": 2}},
  {"tool": "create_curve_sketch", "args": {"plane": "XY", "offset": 20, "curves": [{"line": [2, 20, 58, 20]}]}}
]
```

The call:

```json
{"tool": "web", "args": {"curves": "Sketch2", "thickness": 2}}
```

The answer:

```text
Done: AI: Web. Its id is 'Web1'. Bodies now: Body1: 13728 mm3, 60 x 40 x 20 mm from (0, 0, 0).
```

## More argument examples

- a 2 mm web from Sketch3's curve:
  `{"curves": "Sketch3", "thickness": 2}`

## See also

- Golden models built with its steps (read one with docs_read golden/<id>): `sf_rib_arc`, `sf_rib_depth`, `sf_rib_draft`, `sf_rib_draft_edit`, `sf_rib_draft_pull_flipped`, `sf_rib_draft_top`, `sf_rib_edit_thickness`, `sf_rib_far_from_origin`, `sf_rib_fillet`, `sf_rib_gusset`, `sf_rib_one_side`, `sf_rib_one_side_flip` and 9 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
