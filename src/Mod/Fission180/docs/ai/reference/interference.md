# `interference`: Interference

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: INSPECT > Interference. Category: Inspect and measure. Read-only. Needs a solid body.

## What it does

Find where bodies overlap (Fusion's Interference): every pair that overlaps with the overlapping volume (mm3) and where: places, the biggest first, each with its box (design coordinates), its thinnest side (about how far to move) and the faces of either body that bound it. Two bodies with modeled threads (a jar and its lid): also whether they screw together, the play on each flank and the turn at which they mesh, in one call. bodies: step ids (default every body); include_coincident: count bodies that only touch.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `bodies` | array of strings |  |  | at least 1 item(s) | the bodies (default: all) |
| `include_coincident` | boolean |  | `false` |  |  |

## Answer

A plain sentence, then JSON with: `pairs`. The example below shows a real one.

## Errors

- Without a solid body: `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: two bodies that overlap

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": 40, "y": 10, "length": 40, "width": 20, "height": 20, "operation": "new_body"}}
]
```

The call:

```json
{"tool": "interference", "args": {}}
```

The answer:

```text
1 pair(s) overlap, 4000 mm3 in all. Body1 and Body2 at x 40 to 60, y 10 to 30, z 0 to 10 (10 mm along z).
{"pairs":[
{"body1":"Body1","body2":"Body2","volume_mm3":4000,"ids":["Body","Body001"],"count":1,"places":[{"volume_mm3":4000,"box_mm":{"min":[40,10,0],"max":[60,30,10]},"thinnest_mm":10,"thinnest_along":"z","faces":{"Body":[{"name":"Face5","type":"plane","normal":[0,0,-1],"ref":{"type":"plane","normal":[0,0,-1],"count":1,"body":"Body"}},{"name":"Face6","type":"plane","normal":[0,0,1],"ref":{"type":"plane","normal":[0,0,1],"count":1,"body":"Body"}}],"Body001":[{"name":"Face5","type":"plane","normal":[0,0,-1],"ref":{"type":"plane","normal":[0,0,-1],"count":1,"body":"Body001"}},{"name":"Face4","type":"plane","normal":[0,1,0],"ref":{"type":"plane","normal":[0,1,0],"count":1,"body":"Body001"}}]}}]}]}
```

## More argument examples

- do any parts collide?:
  `{}`

## See also

- Recipe: [enclosure with a lid](fission180://docs/recipes/enclosure-with-lid.md)
- Recipe: [a pair of meshing spur gears](fission180://docs/recipes/gear-pair.md)
- Recipe: [a jar with a screw lid (3D printed threads with clearance)](fission180://docs/recipes/jar-with-screw-lid.md)
- Recipe: [a sheet metal box with a lid, and the flat pieces of both (SHEET METAL)](fission180://docs/recipes/sheet-box-with-lid.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
