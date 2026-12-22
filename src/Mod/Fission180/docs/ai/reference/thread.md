# `thread`: Thread

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CREATE > Thread. Category: Create (SOLID). Changes the design (one undo step). Its undo step is named like "AI: Thread". Needs a solid body.
It builds the design step(s) `thread` (the golden models' step language).

## What it does

Put a thread on round faces (Fusion's Thread). faces: cylinder faces (a shaft or a hole). The size comes from the face unless designation (e.g. M6x1, 1/4-20 UNC) or size is given; standard iso | ansi; direction right | left. modeled: true cuts the real ISO 68-1 groove (false: cosmetic, nothing changes in the solid). full_length, or length (mm) with offset (mm from the start) and from_end. PRINTED threads need a looser fit: clearance 0.1 on bolt and nut both, or 0.2 on one of them (0.4 mm nozzle; the classes leave only hundredths). The answer gives the diameters cut and the play on the flanks. The rim can be chamfered after the thread; interference of the two bodies says whether they screw together, and at which angle.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `faces` (required) | object |  |  |  | the cylinder faces (a face selector: filters type, normal, along, radius, at, all, count, any_of; see get_help topic selectors). Give count. |
| `standard` | `iso` \| `ansi` |  | `"iso"` |  |  |
| `size` | string |  |  |  | nominal size |
| `designation` | string |  |  |  | e.g. M6x1 |
| `thread_class` | string |  |  |  | metal fits: 6g / 6H, 2A / 2B usual; loosest 8g / 8G, 1A / 1B |
| `clearance` | number or string |  |  | >= 0 | mm of room for 3D printing (play, looser fit): moves all the thread's faces away from the other part; modeled only |
| `direction` | `right` \| `left` |  | `"right"` |  |  |
| `modeled` | boolean |  | `false` |  | cut the real thread |
| `full_length` | boolean |  | `true` |  |  |
| `length` | number or string |  |  | > 0 | mm (full_length false) |
| `offset` | number or string |  |  | >= 0 | mm from the start |
| `from_end` | boolean |  | `false` |  | measure from the other end |

## Answer

On success: `Done: <undo title>. Its id is '<id>': <what it is>. Bodies now: <each solid body's volume in mm3, size in mm and lowest corner>.` (some steps report no id; `are as before` when no body changed), then where it is; `These steps now fail: ...` when the change broke later steps, and `Warning: no solid changed ...` when it changed no solid at all. On failure nothing changes and the answer is `Not done (<undo title>): <the reason>`.

## Errors

- Without a solid body: `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Called without arguments, the arguments are refused before anything runs: `Not done: faces is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When Fission 180 cannot build the step (a selector that picks another number of elements than `count`, a size that does not fit, an id that does not exist), the answer is `Not done (<undo title>): <reason>` and nothing changes; [troubleshooting](fission180://docs/troubleshooting.md) lists the usual causes.

## Example 1: a 12 mm modeled M10 thread on the 10 mm shaft

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "primitive", "args": {"kind": "cylinder", "plane": "XY", "diameter": 10, "height": 30}}
]
```

The call:

```json
{"tool": "thread", "args": {"faces": {"type": "cylinder", "radius": 5, "count": 1}, "modeled": true, "full_length": false, "length": 12}}
```

The answer:

```text
Done: AI: Thread. Its id is 'Thread1'. Bodies now: Body1: 2177.66 mm3, 10 x 10 x 30 mm from (-5, -5, 0). Cut: 9.85 mm major, 8.28 mm minor diameter (outside thread). Play: 0.05 mm on each flank with a standard 6H nut on it.
```

## More argument examples

- an 8 mm modeled thread on the 6 mm shaft:
  `{"faces": {"type": "cylinder", "radius": 3, "count": 1}, "modeled": true, "full_length": false, "length": 8}`
- a thread for 3D printing: a looser fit, 0.2 mm of play on every face:
  `{"faces": {"type": "cylinder", "radius": 3, "count": 1}, "modeled": true, "clearance": 0.2}`

## See also

- Recipe: [a jar with a screw lid (3D printed threads with clearance)](fission180://docs/recipes/jar-with-screw-lid.md)
- Recipe: [threaded fastener (hex bolt M8 x 30)](fission180://docs/recipes/threaded-fastener.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `book_chamfer_after_modeled_thread`, `book_thread_cosmetic_on_side_plane`, `book_thread_dragged_before_chamfer`, `book_thread_face_offset`, `book_thread_m6_in_6mm_hole`, `book_thread_pipe_g14`, `book_thread_quarter_inch_before_chamfer`, `book_thread_stops_at_chamfer`, `book_thread_survives_deleted_chamfer`, `thread_edit_length`, `thread_hole_modeled`, `thread_second_after_modeled` and 5 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
