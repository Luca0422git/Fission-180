# `create_sketch`: Create sketch

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CREATE > Create Sketch. Category: Sketch. Changes the design (one undo step). Its undo step is named like "AI: Sketch on XY". Needs nothing.
It builds the design step(s) `sketch` (the golden models' step language).

## What it does

Create a sketch with closed shapes (and lines) in it, ready for extrude, revolve or hole. It becomes one timeline step; its id is the profile for the next tools. (rules: [sketches](fission180://docs/tools.md#help-sketches)) (rules: [geometry](fission180://docs/tools.md#help-geometry)) Every shape comes fully locked (rect, circle, slot; outlines: polyline, segments, line, polygon, ellipse), as a Fusion user leaves a sketch: level, square, tangent, equal and symmetric (about the sketch's axes) where drawn so, with named dimensions the answer lists: <name>.width, .height, .w1, .h1 (walls and steps, the thinnest first), .r, .x, .y; change one with set_sketch_dimension. A circle in the middle of a slot's end or of another circle sits on it: one pair of dimensions places both. A corner's coordinate may be a parameter too (["box_l", 0]): that corner then follows it. All lengths are in millimetres (mm) and all angles in degrees. A length may also be given as a text with its unit, as a person types it ("1 1/2 in", "3/4 in", "38 mm"); a text without a unit is in the design's units (get_design: design_units).

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `plane` | `XY` \| `XZ` \| `YZ` |  |  |  |  |
| `offset` | number or string |  | `0` |  | mm along the plane's normal (XZ: +Y, as in Fusion) |
| `face` | object |  |  |  | Instead of plane: the flat face to sketch on (one face). With plane and offset too: the sketch lies on that face (the face at that offset) in the plane's axes, and follows the face when the part changes (a pocket or a hole on a plate's top stays on top when the plate gets thicker). A selector picks faces or edges by their geometry, never by names like "Edge7": type, normal [x, y, z], parallel [x, y, z], along [x, y, z], radius, on_faces / not_on_faces (a face selector), at {"axis": "x"\|"y"\|"z", "value": "max"\|"min"\|mm} (or a list), loop outer \| inner (with on_faces), near [x, y, z] (the nearest one), all, any_of [selectors], count (always give it: the tool refuses a different number). Example: the 4 top edges of a box {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}. The full rules: the server's instructions (Selectors) or get_help topic selectors. |
| `on` | string |  |  |  | Instead of plane: the id of a construction plane (construct_plane) to sketch on |
| `dimensions` | `sizes` \| `origin` \| `none` |  | `"sizes"` |  | of outlines: sizes = lengths of their sides; origin = every corner from the sketch's axes (a profile to revolve: radii and heights); none = only joined, still loose (rect, circle and slot always have theirs) |
| `auto_project` | boolean |  |  |  | with face: project the face's edges into the sketch, as Fusion does |
| `geometry` (required) | array of objects |  |  |  | (rules: [geometry](fission180://docs/tools.md#help-geometry)) []: an empty sketch, for sketch_text next. |
| `name` | string |  |  |  | a descriptive name for the new sketch: an unnamed body or sketch must be renamed before the next change |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: geometry is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.

## Example 1: a 60 x 40 rectangle on XY whose dimensions are named base.width / base.height

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}}
```

The answer:

```text
Done: AI: Sketch on XY. Its id is 'Sketch1': 1 closed area. No solid body yet. Dimensions: base.width 60, base.height 40; at 0: base.x, base.y. Fully locked: nothing can be dragged.
```

## Example 2: a circle on the plate's top face

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}}
]
```

The call:

```json
{"tool": "create_sketch", "args": {"face": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}, "geometry": [{"circle": [30, 20, 5]}]}}
```

The answer:

```text
Done: AI: Sketch on face. Its id is 'Sketch2': 1 closed area. The body's size and place are as before. It is on the face at x 0 to 60, y 0 to 40, z 10, facing +Z. Its x, y are the body's; an extrude goes +Z, out of the part: a cut needs flip true. Dimensions: g0.diameter 10, g0.x 30, g0.y 20. Fully locked: nothing can be dragged.
```

## More argument examples

- a 40 x 20 mm rectangle on the XY plane, its sizes named base.width / base.height:
  `{"plane": "XY", "geometry": [{"rect": [0, 0, 40, 20], "name": "base"}]}`
- a 6 mm circle 10 mm above XY (on top of a 10 mm thick part):
  `{"plane": "XY", "offset": 10, "geometry": [{"circle": [20, 10, 3]}]}`

## See also

- Recipe: [an assembly drawing with an exploded view, balloons and a parts list](fission180://docs/recipes/assembly-drawing.md)
- Recipe: [L bracket with mounting holes](fission180://docs/recipes/bracket.md)
- Recipe: [check a part before it is made (draft, inner rounds, reach, smoothness)](fission180://docs/recipes/check-before-making.md)
- Recipe: [does the fan keep the chip cool enough? (Electronics Cooling)](fission180://docs/recipes/electronics-cooling.md)
- Recipe: [enclosure with a lid](fission180://docs/recipes/enclosure-with-lid.md)
- Recipe: [an exploded-view video of an assembly (ANIMATION)](fission180://docs/recipes/exploded-view-video.md)
- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- Recipe: [flange with a bolt circle](fission180://docs/recipes/flange-bolt-pattern.md)
- Recipe: [free shapes with a form (a mouse, a knob, a bottle with a handle, a chair shell)](fission180://docs/recipes/form-shapes.md)
- Recipe: [a real hinge (knuckles, pin, play), on a lid that swings open](fission180://docs/recipes/hinge-with-pin.md)
- Recipe: [an assembly that moves (hinge, linked slider, stop)](fission180://docs/recipes/hinged-assembly.md)
- Recipe: [a laser-cut sheet metal bracket and its flat pattern (SHEET METAL)](fission180://docs/recipes/laser-cut-bracket.md)
- Recipe: [lofted handle](fission180://docs/recipes/lofted-handle.md)
- Recipe: [a mesh (STL, OBJ, 3MF, a scan) into a solid](fission180://docs/recipes/mesh-to-solid.md)
- Recipe: [mill a pocketed plate on a CNC router (MANUFACTURE)](fission180://docs/recipes/mill-pocketed-plate.md)
- Recipe: [one-part cover with screw posts](fission180://docs/recipes/one-part-cover.md)
- Recipe: [parametric mounting plate](fission180://docs/recipes/parametric-plate.md)
- Recipe: [a fully dimensioned part drawing](fission180://docs/recipes/part-drawing.md)
- Recipe: [pen cup for the 3D printer](fission180://docs/recipes/pen-cup.md)
- Recipe: [a plastic enclosure with bosses, a lip and a snap fit (PLASTIC)](fission180://docs/recipes/plastic-enclosure.md)
- Recipe: [flat plate with a hole in every corner](fission180://docs/recipes/plate-corner-holes.md)
- Recipe: [rebuild a part that has no timeline (reverse engineering)](fission180://docs/recipes/reverse-engineer.md)
- Recipe: [revolved knob with grip grooves](fission180://docs/recipes/revolved-knob.md)
- Recipe: [stepped shaft with a keyway](fission180://docs/recipes/shaft-with-keyway.md)
- Recipe: [a sheet metal box with a lid, and the flat pieces of both (SHEET METAL)](fission180://docs/recipes/sheet-box-with-lid.md)
- Recipe: [sheet-like U bracket (thin extrude with bends)](fission180://docs/recipes/sheet-like-part.md)
- Recipe: [a sheet metal drawing with the flat pattern, a bend table and bend notes](fission180://docs/recipes/sheet-metal-drawing.md)
- Recipe: [cantilever snap-fit hook](fission180://docs/recipes/snap-fit.md)
- Recipe: [is this bracket strong enough? (Static Stress)](fission180://docs/recipes/static-stress.md)
- Recipe: [threaded fastener (hex bolt M8 x 30)](fission180://docs/recipes/threaded-fastener.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `blend_chamfer_angle`, `blend_chamfer_top_face`, `blend_chamfer_two_flip`, `blend_edit_keeps_later_chamfer`, `blend_fillet_boss_feature`, `blend_fillet_edit_radius`, `blend_fillet_presspull_radius`, `blend_fillet_slot_chain`, `blend_fillet_top_face`, `blend_insert_chamfer_before_fillet`, `bodies_combine_cut`, `bodies_combine_cut_cylinder` and 618 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
