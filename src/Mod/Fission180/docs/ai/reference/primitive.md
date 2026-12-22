# `primitive`: Box / Cylinder / Sphere / Torus

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CREATE > Box, Cylinder, Sphere, Torus. Category: Create (SOLID). Changes the design (one undo step). Its undo step is named like "AI: Box". Needs nothing.
It builds the design step(s) `sf_primitive` (the golden models' step language).

## What it does

Make a box, cylinder, sphere or torus (Fusion's primitives) on an origin plane, a flat face or a construction plane, in that plane's own x / y frame; offset starts it that far above (a minus: below) the plane. box: x, y (first corner), length, width, height (signed: a negative height goes below the plane), sx / sy (+1 / -1: the side the box goes to); cylinder: x, y (centre), diameter, height; sphere: x, y, diameter; torus: x, y, inner_diameter, torus_diameter, position inside | center | outside. operation auto (what the dialog picks: cut when more than half of it is inside shown bodies, cutting the body it goes into most, also one other than the plane's; join when it touches a body of the active component; else new_body), join, cut, intersect, new_body or new_component. (rules: [expressions](fission180://docs/tools.md#help-expressions)) All lengths are in millimetres (mm) and all angles in degrees. A length may also be given as a text with its unit, as a person types it ("1 1/2 in", "3/4 in", "38 mm"); a text without a unit is in the design's units (get_design: design_units).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `kind` (required) | `box` \| `cylinder` \| `sphere` \| `torus` |  |  |  |  |
| `plane` | string or object |  |  |  | "XY" \| "XZ" \| "YZ" (an origin plane of the current body), {"face": selector} (a flat face of the part, as clicked) or {"construct": id} (a construction plane) |
| `x` | number or string |  | `0` |  | x in the plane (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `y` | number or string |  | `0` |  | y in the plane (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `offset` | number or string |  | `0` |  | starts this far above the plane, below it with a minus (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `sx` | integer |  | `1` |  | +1 / -1 |
| `sy` | integer |  | `1` |  | +1 / -1 |
| `length` | number or string |  |  |  | box length (x) (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `width` | number or string |  |  |  | box width (y) (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `height` | number or string |  |  |  | height along the plane's normal (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `diameter` | number or string |  |  | > 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `inner_diameter` | number or string |  |  | > 0 | torus: inner diameter (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `torus_diameter` | number or string |  |  | > 0 | torus: the tube's diameter (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `position` | `inside` \| `center` \| `outside` |  | `"inside"` |  | torus |
| `operation` | `auto` \| `join` \| `cut` \| `intersect` \| `new_body` \| `new_component` |  | `"auto"` |  |  |
| `expressions` | object |  |  |  | {field: formula}: a parameter or formula typed in a field (it keeps driving it) |
| `name` | string |  |  |  | a descriptive name for the new body (several: numbered), e.g. "Base plate" (required in effect: unnamed bodies and sketches must be renamed before the next change) |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: kind is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.
- A size that does not fit (`torus_diameter`) is refused, never built smaller in its place: the reason ends with the largest value that fits, found by trying smaller ones (`Largest radius that fits here: 19.99 mm (30 mm does not; ... give radius 19.99 or less).`; `Furthest ... that fits here` for a value below 0). When not even the smallest value fits, the reason says that instead (`No smaller radius fits either: Fission 180 tried down to 0.01 mm.`). A value given as a formula is not searched. See [troubleshooting](fission180://docs/troubleshooting.md#a-size-that-does-not-fit).

## Example 1: a 40 x 20 x 10 box

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "primitive", "args": {"kind": "box", "plane": "XY", "length": 40, "width": 20, "height": 10}}
```

The answer:

```text
Done: AI: Box. Its id is 'Primitive1'. Bodies now: Body1: 8000 mm3, 40 x 20 x 10 mm from (0, 0, 0).
```

## More argument examples

- a 40 x 20 x 10 box at the origin:
  `{"kind": "box", "plane": "XY", "length": 40, "width": 20, "height": 10}`
- a boss on the top face:
  `{"kind": "cylinder", "plane": {"face": {"normal": [0, 0, 1], "count": 1}}, "x": 20, "y": 10, "diameter": 8, "height": 5}`
- a 5 mm plate, 30 mm above the ground plane:
  `{"kind": "box", "offset": 30, "length": 20, "width": 20, "height": 5}`

## See also

- Recipe: [check a part before it is made (draft, inner rounds, reach, smoothness)](fission180://docs/recipes/check-before-making.md)
- Recipe: [a mesh (STL, OBJ, 3MF, a scan) into a solid](fission180://docs/recipes/mesh-to-solid.md)
- Recipe: [mill a pocketed plate on a CNC router (MANUFACTURE)](fission180://docs/recipes/mill-pocketed-plate.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `anim_auto_explode_one_level`, `anim_sequential_transform_reverse`, `cam_block_contour3d`, `cam_block_side_setup`, `cam_plate_face_contour_drill`, `direct_silhouette_body_sphere`, `direct_silhouette_edit_to_faces`, `direct_silhouette_faces_sphere`, `pattern_circ_after_primitive_off_origin`, `plastic2_lip_round_rim`, `plastic2_lip_tip_radius`, `sf_auto_cut_other_body` and 27 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
