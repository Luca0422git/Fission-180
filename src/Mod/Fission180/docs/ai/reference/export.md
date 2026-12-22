# `export`: Export

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: File > Export. Category: Import and export. Writes files. Needs an open design.

## What it does

Export the design's bodies to a file: format step (.step / .stp), stl or 3mf (for 3D printing). path is a full path; a file that is already there is replaced only with overwrite true (else refused, naming it; nobody is asked). Also: iges (.igs), stl_ascii, obj, brep, fbx, usdz and usda (meshes with names and colours), sat (bodies with flat faces only, else refused), and dxf or dwg (one sketch, or one flat face, as 2D curves: give sketch or face; dwg only with a free converter installed, else refused in words). bodies: step ids of the bodies to write (default every visible body); mesh formats take refinement Low | Medium | High (Fusion's presets), unit (Millimeter, Centimeter, Meter, Inch, Foot) and one_file_per_body. STEP keeps the components (and the colours when Fission 180's window is open); mesh files keep only the triangles. No exchange file keeps the timeline, sketches or parameters. The answer lists, after the file written, what this file does not keep of this design ("Not kept in this file:" and one line each: the timeline steps, sketches, hidden bodies, colours, names, bodies merged into one mesh...), the same facts File > Export's message shows; nothing is listed when nothing is lost.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `format` (required) | `step` \| `stl` \| `3mf` \| `iges` \| `stl_ascii` \| `obj` \| `brep` \| `dxf` \| `fbx` \| `usdz` \| `usda` \| `sat` \| `dwg` |  |  |  |  |
| `path` (required) | string |  |  |  |  |
| `bodies` | array of strings |  |  | at least 1 item(s) | the bodies to write (default: every visible body) |
| `sketch` | string |  |  |  | format dxf: the sketch to write |
| `face` | object |  |  |  | format dxf: the flat face to write (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `refinement` | `Low` \| `Medium` \| `High` |  | `"Medium"` |  |  |
| `unit` | `Millimeter` \| `Centimeter` \| `Meter` \| `Inch` \| `Foot` |  | `"Millimeter"` |  |  |
| `one_file_per_body` | boolean |  | `false` |  | mesh formats: one file per body |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: format is missing; path is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: an STL for 3D printing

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
{"tool": "export", "args": {"format": "stl", "path": "/home/me/fission180/plate.stl"}}
```

The answer:

```text
Exported /home/me/fission180/plate.stl (208 triangles).
Not kept in this file:
- the timeline (4 steps): the file holds the finished shapes only
- 2 sketches
- exact curves: 1 curved face becomes small flat triangles (within 0.0508 mm)
```

## Example 2: a STEP file for other CAD programs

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
{"tool": "export", "args": {"format": "step", "path": "/home/me/fission180/plate.step"}}
```

The answer:

```text
Exported /home/me/fission180/plate.step.
Not kept in this file:
- the timeline (4 steps): the file holds the finished shapes only
- 2 sketches
```

## More argument examples

- an STL for 3D printing:
  `{"format": "stl", "path": "/home/me/part.stl"}`
- Sketch1 as a DXF for a laser cutter:
  `{"format": "dxf", "path": "/home/me/outline.dxf", "sketch": "Sketch1"}`
- a flat plate for a laser cutter: its top face:
  `{"format": "dxf", "path": "/home/me/plate.dxf", "face": {"normal": [0, 0, 1], "count": 1}}`

## See also

- Recipe: [enclosure with a lid](fission180://docs/recipes/enclosure-with-lid.md)
- Recipe: [a mesh (STL, OBJ, 3MF, a scan) into a solid](fission180://docs/recipes/mesh-to-solid.md)
- Recipe: [rebuild a part that has no timeline (reverse engineering)](fission180://docs/recipes/reverse-engineer.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
