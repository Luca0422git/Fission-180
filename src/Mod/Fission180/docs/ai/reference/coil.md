# `coil`: Coil

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CREATE > Coil. Category: Create (SOLID). Changes the design (one undo step). Its undo step is named like "AI: Coil". Needs nothing.
It builds the design step(s) `sf_coil` (the golden models' step language).

## What it does

Make a coil (spring, helix) or a flat spiral (Fusion's Coil): plane and x / y of its centre, diameter, type rev_height (revolutions + height), rev_pitch, height_pitch or spiral; revolutions, height, pitch (mm per turn), angle (taper, degrees), clockwise; section circular | square | tri_ext | tri_int, section_position inside | center | outside, section_size (mm). operation auto, join, cut, intersect, new_body. All lengths are in millimetres (mm) and all angles in degrees. A length may also be given as a text with its unit, as a person types it ("1 1/2 in", "3/4 in", "38 mm"); a text without a unit is in the design's units (get_design: design_units).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `plane` | string or object |  |  |  | "XY" \| "XZ" \| "YZ" (an origin plane of the current body), {"face": selector} (a flat face of the part, as clicked) or {"construct": id} (a construction plane) |
| `x` | number or string |  | `0` |  | (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `y` | number or string |  | `0` |  | (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `diameter` | number or string |  | `20` | > 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `type` | `rev_height` \| `rev_pitch` \| `height_pitch` \| `spiral` |  | `"rev_height"` |  |  |
| `revolutions` | number |  | `5` | > 0 |  |
| `height` | number or string |  | `20` |  | (mm) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `pitch` | number or string |  | `4` | > 0 | mm per turn A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `angle` | number | deg | `0` |  | taper (degrees) |
| `clockwise` | boolean |  | `true` |  |  |
| `section` | `circular` \| `square` \| `tri_ext` \| `tri_int` |  | `"circular"` |  |  |
| `section_position` | `inside` \| `center` \| `outside` |  | `"inside"` |  |  |
| `section_size` | number or string |  | `2` | > 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `operation` | `auto` \| `join` \| `cut` \| `intersect` \| `new_body` |  | `"auto"` |  | auto (default: what the dialog picks by itself: cut when more than half of it goes into shown bodies of any component, which it then cuts; join when it touches a body of the active component; else new_body), join, cut, intersect or new_body |
| `expressions` | object |  |  |  | {field: formula}: a parameter or formula typed in a field (it keeps driving it) |
| `name` | string |  |  |  | a descriptive name for the new body (several: numbered), e.g. "Base plate" (required in effect: unnamed bodies and sketches must be renamed before the next change) |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.
- A size that does not fit (`angle`, `section_size`) is refused, never built smaller in its place: the reason ends with the largest value that fits, found by trying smaller ones (`Largest radius that fits here: 19.99 mm (30 mm does not; ... give radius 19.99 or less).`; `Furthest ... that fits here` for a value below 0). When not even the smallest value fits, the reason says that instead (`No smaller radius fits either: Fission 180 tried down to 0.01 mm.`). A value given as a formula is not searched. See [troubleshooting](fission180://docs/troubleshooting.md#a-size-that-does-not-fit).

## Example 1: a 4-turn spring, 20 mm tall

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "coil", "args": {"plane": "XY", "diameter": 20, "revolutions": 4, "height": 20, "section_size": 2}}
```

The answer:

```text
Done: AI: Coil. Its id is 'Coil1'. Bodies now: Body1: 710.612 mm3, 20 x 20 x 22 mm from (-10, -10, -1).
```

## More argument examples

- a 6-turn spring, 30 mm tall:
  `{"plane": "XY", "diameter": 20, "revolutions": 6, "height": 30, "section_size": 2}`

## See also

- Golden models built with its steps (read one with docs_read golden/<id>): `sf_coil_basic`, `sf_coil_cut_block`, `sf_coil_edit_turns`, `sf_coil_old_narrow_upgraded`, `sf_coil_param_driven`, `sf_coil_section_inside_outside`, `sf_coil_square_spiral`, `sf_coil_taper_height_pitch_param`, `sf_coil_taper_narrow`, `sf_coil_taper_param_driven`, `sf_coil_taper_raised_narrow_down`, `sf_coil_taper_raised_widen` and 2 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
