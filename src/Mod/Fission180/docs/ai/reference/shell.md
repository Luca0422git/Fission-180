# `shell`: Shell

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > MODIFY > Shell. Category: Modify. Changes the design (one undo step). Its undo step is named like "AI: Shell 2 mm". Needs a solid body.
It builds the design step(s) `shell`, `sf_shell`, `sf_shell_bodies` (the golden models' step language).

## What it does

Hollow the current body out with a wall thickness (Fission 180's Shell). faces: the faces to remove (open), a face selector, e.g. the top face {"normal": [0, 0, 1], "count": 1}. direction inside (default: the outside stays where it is) or outside. More of Fusion's dialog: body: true (hollow and closed, no face removed), direction both with inside / outside thicknesses, shell_type sharp | rounded (rounded outer corners), bodies [{"body": step id, "faces": selector}] (one Shell over several bodies). All lengths are in millimetres (mm) and all angles in degrees. A length may also be given as a text with its unit, as a person types it ("1 1/2 in", "3/4 in", "38 mm"); a text without a unit is in the design's units (get_design: design_units).

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `faces` | object |  |  |  | The faces to remove. A selector picks faces or edges by their geometry, never by names like "Edge7": type, normal [x, y, z], parallel [x, y, z], along [x, y, z], radius, on_faces / not_on_faces (a face selector), at {"axis": "x"\|"y"\|"z", "value": "max"\|"min"\|mm} (or a list), loop outer \| inner (with on_faces), near [x, y, z] (the nearest one), all, any_of [selectors], count (always give it: the tool refuses a different number). Example: the 4 top edges of a box {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}. The full rules: the server's instructions (Selectors) or get_help topic selectors. |
| `thickness` | number or string |  |  | > 0 |  |
| `direction` | `inside` \| `outside` \| `both` |  | `"inside"` |  |  |
| `body` | boolean |  |  |  | hollow the whole body, closed (no face removed) |
| `inside` | number or string |  |  | > 0 | inside thickness (mm) |
| `outside` | number or string |  |  | > 0 | outside thickness (mm) |
| `shell_type` | `sharp` \| `rounded` |  | `"sharp"` |  |  |
| `bodies` | array of objects |  |  | at least 1 item(s) | several bodies in one Shell |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Without a solid body: `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Called without arguments, the arguments are refused before anything runs: `Not done: give faces (the faces to remove) or body: true (hollow, closed); thickness is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.
- A size that does not fit (`inside`, `outside`, `thickness`) is refused, never built smaller in its place: the reason ends with the largest value that fits, found by trying smaller ones (`Largest radius that fits here: 19.99 mm (30 mm does not; ... give radius 19.99 or less).`; `Furthest ... that fits here` for a value below 0). When not even the smallest value fits, the reason says that instead (`No smaller radius fits either: Fission 180 tried down to 0.01 mm.`). A value given as a formula is not searched. See [troubleshooting](fission180://docs/troubleshooting.md#a-size-that-does-not-fit).

## Example 1: hollow the plate, open at the top, 2 mm walls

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
{"tool": "shell", "args": {"faces": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}, "thickness": 2}}
```

The answer:

```text
Done: AI: Shell 2 mm. Its id is 'Shell1'. Bodies now: Body1: 7872 mm3, 60 x 40 x 10 mm from (0, 0, 0).
```

## More argument examples

- an open box with 2 mm walls:
  `{"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": 2}`

## See also

- Recipe: [does the fan keep the chip cool enough? (Electronics Cooling)](fission180://docs/recipes/electronics-cooling.md)
- Recipe: [enclosure with a lid](fission180://docs/recipes/enclosure-with-lid.md)
- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- Recipe: [a free-form object from one sentence (a knife handle for a tang, a hollow mouse in two halves, a bicycle saddle)](fission180://docs/recipes/form-objects.md)
- Recipe: [a real hinge (knuckles, pin, play), on a lid that swings open](fission180://docs/recipes/hinge-with-pin.md)
- Recipe: [one-part cover with screw posts](fission180://docs/recipes/one-part-cover.md)
- Recipe: [pen cup for the 3D printer](fission180://docs/recipes/pen-cup.md)
- Recipe: [a plastic enclosure with bosses, a lip and a snap fit (PLASTIC)](fission180://docs/recipes/plastic-enclosure.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `edit_extrude_then_shell`, `plastic2_groove_only`, `plastic2_lip_and_groove`, `plastic2_lip_drafted`, `plastic2_lip_open_chain`, `plastic2_lip_root_radius`, `plastic2_lip_suppress`, `plastic2_lip_swap`, `plastic2_snap_distance`, `plastic2_snap_edit_taper`, `plastic2_snap_loop`, `plastic2_snap_parallel` and 39 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
