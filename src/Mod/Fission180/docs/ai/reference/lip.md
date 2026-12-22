# `lip`: Lip

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: PLASTIC > CREATE > Lip. Category: Plastic. Changes the design (one undo step). Its undo step is named like "AI: Lip (lip)". Needs a solid body.
It builds the design step(s) `sf_lip` (the golden models' step language).

## What it does

Fusion's Lip (Lip, Groove or Lip And Groove): a lip on the rim of one half of a plastic part and the matching groove in the other half, so the two locate and seal. rim: inner or outer, the whole inside or outside outline of the rim in one go (the flat face where the two halves meet, or the one face picks), the lip stands along it; or edges: the rim's edges (a closed or open chain round the flat parting face). of: the body they are on (a step id, default the active body, which stays active); type lip_and_groove (default: the lip here, the groove in the touching body, mate: a step of that body, default found) | lip | groove; swap (the groove here, the lip on the mate); guide pull (the rim face's normal, default) | face. lip_width, lip_height, groove_width, groove_depth, clearance, clearance_height, inner_draft / outer_draft (degrees), tip_radius, root_radius (mm). Sizes left out follow the plastic rule assigned to the design (plastic_rule; Default (mm): 2 mm walls, 1 degree draft, 0.1 mm clearance) and keep following it when it changes.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `rim` | `inner` \| `outer` |  |  |  | the rim's whole inside / outside outline |
| `face` | object |  |  |  | with rim: the flat rim face (default: the one that meets the other half) (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `edges` | object |  |  |  | instead of rim: the rim's edges (an edge selector: filters type, parallel, radius, on_faces, not_on_faces, at, all, count, any_of; see get_help topic selectors). Give count. |
| `of` | string |  |  |  | the body the rim is on (a step in it) |
| `mate` | string |  |  |  | lip_and_groove: the touching body (a step in it) |
| `type` | `lip_and_groove` \| `lip` \| `groove` |  | `"lip_and_groove"` |  |  |
| `guide` | `pull` \| `face` |  | `"pull"` |  |  |
| `swap` | boolean |  | `false` |  |  |
| `lip_width` | number or string |  |  | > 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `lip_height` | number or string |  |  | > 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `clearance` | number or string |  |  | >= 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `clearance_height` | number or string |  |  | >= 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `groove_width` | number or string |  |  | > 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `groove_depth` | number or string |  |  | > 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `inner_draft` | number | deg |  | >= 0 | (degrees) |
| `outer_draft` | number | deg |  | >= 0 | (degrees) |
| `tip_radius` | number or string |  |  | >= 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `root_radius` | number or string |  |  | >= 0 | mm A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Without a solid body: `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Called without arguments, the arguments are refused before anything runs: `Not done: give edges (the rim's edges) or rim (inner or outer), one of them.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.

## Example 1: a 1 x 1 mm lip on the cylinder's top rim

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "primitive", "args": {"kind": "cylinder", "plane": "XY", "diameter": 16, "height": 10}}
]
```

The call:

```json
{"tool": "lip", "args": {"edges": {"type": "circle", "at": {"axis": "z", "value": "max"}, "count": 1}, "type": "lip", "lip_width": 1, "lip_height": 1}}
```

The answer:

```text
Done: AI: Lip (lip). Its id is 'Lip1'. Bodies now: Body1: 2056.92 mm3, 16 x 16 x 11 mm from (-8, -8, 0). On Body1: lip 1 wide x 1 high (mm).
```

## More argument examples

- a 1 x 1 mm lip on the round top rim of a cylinder:
  `{"edges": {"type": "circle", "at": {"axis": "z", "value": "max"}, "count": 1}, "type": "lip", "lip_width": 1, "lip_height": 1}`
- a lip along the inside of the base's rim, its groove in the lid resting on it:
  `{"rim": "inner", "of": "Shell1", "mate": "Shell2"}`

## See also

- Recipe: [a plastic enclosure with bosses, a lip and a snap fit (PLASTIC)](fission180://docs/recipes/plastic-enclosure.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `plastic2_groove_only`, `plastic2_lip_and_groove`, `plastic2_lip_drafted`, `plastic2_lip_face_guide`, `plastic2_lip_open_chain`, `plastic2_lip_root_radius`, `plastic2_lip_round_rim`, `plastic2_lip_suppress`, `plastic2_lip_swap`, `plastic2_lip_tip_radius`, `plastic2_split_enclosure`
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
