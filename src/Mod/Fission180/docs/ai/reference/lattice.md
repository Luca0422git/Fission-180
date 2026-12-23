# `lattice`: Volumetric Lattice

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > MODIFY > Volumetric Lattice. Category: Modify. Changes the design (one undo step). Its undo step is named like "AI: Lattice in Body". Needs an open design.

## What it does

Fill a solid body (or a closed mesh body) with a lattice inside a solid skin: lighter parts for 3D printing. The outside stays exactly as it is. open_faces leaves the skin away on some faces, skin 0 everywhere: the lattice then ends in the body's own flat faces and sharp edges. cell_shape gyroid (default; strong every way, prints without supports), schwarz_p, schwarz_d (walls), cross, x_cell, octet (struts: cubic, body centred, octet truss) or x_cell_2_5d (standing walls). solidity (percent of the inside that is filled, met within 2 %) or thickness (mm of the walls or struts). grade changes the density through the body: along an axis, from_skin inward, or between_faces; to_solidity / to_thickness is where it ends. blend rounds the corners where the walls or struts meet the skin (such parts crack there). drain makes a hole into every empty space that is closed all round (resin and powder stay in otherwise; a gyroid or schwarz has two such spaces, struts one). The result is a MESH body (closed, for export and mesh_modify); the solid body is used up, so finish fillets, holes and the like first: solid tools refuse a mesh. lattice: the id of an existing one changes only what you give. estimate true: only says how many triangles it would have, changes nothing.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `body` | string |  |  |  | the solid or mesh body to fill (default: the only one) |
| `lattice` | string |  |  |  | change this lattice (its id) instead of making one |
| `fill` | `body` \| `hollow` |  | `"body"` |  | hollow: fill the closed hollow of a shelled body (shell with no open face); its own wall stays as it is and is the skin |
| `cell_shape` | `gyroid` \| `schwarz_p` \| `schwarz_d` \| `cross` \| `x_cell` \| `x_cell_2_5d` \| `octet` |  | `"gyroid"` |  |  |
| `cell_size` | number or string |  | `6` | > 0 | the cell's size (mm) |
| `cell_sizes` | array of 3 number or strings |  |  |  | the cell's size along x, y and z (mm) |
| `solidity` | number |  | `30` | > 0, <= 99 | percent of the inside that is filled |
| `thickness` | number or string |  |  | > 0 | instead of solidity: the walls' or struts' thickness (mm) |
| `grade` | object |  |  |  | a density that changes through the body |
| `grade.kind` (required) | `along` \| `from_skin` \| `between_faces` \| `none` |  |  |  | how the density changes; none: the same everywhere |
| `grade.to_solidity` | number |  |  | > 0, <= 99 | percent where the change ends |
| `grade.to_thickness` | number or string |  |  | > 0 | mm where the change ends |
| `grade.axis` | `x` \| `y` \| `z` |  |  |  | along: from the body's low end to its high end |
| `grade.within` | number or string |  | `10` | > 0 | from_skin: how deep the change goes (mm) |
| `grade.start` | object |  |  |  | between_faces: where solidity / thickness is met (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `grade.end` | object |  |  |  | between_faces: where to_solidity / to_thickness is met (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `skin` | number or string |  | `1.2` | >= 0 | how thick the solid wall round the lattice is (mm); 0: none, the body's faces cut the lattice off |
| `open_faces` | object |  |  |  | faces without that wall: the lattice reaches them and is open there (powder and resin can run out) (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `blend` | number or string |  | `0` | >= 0 | the radius with which walls or struts run into the skin (mm); 0: a sharp corner. Up to about an eighth of the cell |
| `drain` | object |  |  |  | drain holes through the skin; {} for the usual ones. The answer says how many empty spaces there are and how many stay closed |
| `drain.diameter` | number or string |  | `3` | >= 0 | mm; 0: no drain holes (to take them away again) |
| `drain.faces` | object |  |  |  | the faces the holes go through (default: into the lowest places) (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `drain.at` | array of 3 number or strings |  |  |  | a point [x, y, z] the holes should be near to (mm) |
| `skin_on` | `all_faces` \| `open_faces` \| `none` |  |  |  | only to change a lattice back: which faces have the wall |
| `move` | array of 3 number or strings |  |  |  | the cells moved by [x, y, z] (mm) |
| `turn` | array of 3 numbers | deg |  |  | the cells turned about x, then y, then z (degrees) |
| `refinement` | `low` \| `medium` \| `high` |  | `"medium"` |  |  |
| `name` | string |  |  |  | the mesh body's name (default: the body's) |
| `estimate` | boolean |  | `false` |  | true: only how many triangles, nothing is made |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a gyroid fills 30 % of the plate's inside, under a skin of 1 mm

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
{"tool": "lattice", "args": {"body": "Body", "solidity": 30, "skin": 1, "cell_size": 5, "name": "Light plate"}}
```

The answer:

```text
Done: AI: Lattice in Body. The mesh body Light plate (id 'VolumetricLattice'): 232,736 triangles, 60 x 40 x 10 mm, closed (watertight), 11665.3 mm3. 30.1 % of its inside is filled (asked: 30 %); it weighs 48.6 % of a solid body. Walls 0.48 mm thick. 2 separate empty spaces, closed all round. Loose powder or resin stays inside a closed space (drain or open_faces lets it out); for filament printing that is no matter. Body1 is used up by it (hidden; undo brings it back). It is a mesh body: export or print_part writes it, mesh_modify changes it; fillet, hole and the other solid tools cannot. No solid body yet.
Took about 1 s.
```

## More argument examples

- a gyroid filling a quarter of the inside:
  `{"body": "Body", "solidity": 25}`
- a truss of 1.5 mm struts:
  `{"body": "Body", "cell_shape": "octet", "cell_size": 10, "thickness": 1.5, "skin": 2}`
- denser at the bottom:
  `{"body": "Body", "solidity": 40, "grade": {"kind": "along", "axis": "z", "to_solidity": 15}}`
- open at the bottom, so that resin or powder runs out:
  `{"body": "Body", "solidity": 20, "skin": 2, "open_faces": {"type": "plane", "normal": [0, 0, -1]}}`
- rounded where the walls meet the skin, with a drain hole into each empty space:
  `{"body": "Body", "solidity": 25, "blend": 0.8, "drain": {"diameter": 3}}`
- change one that is there:
  `{"lattice": "VolumetricLattice", "solidity": 35}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
