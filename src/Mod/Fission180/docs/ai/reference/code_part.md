# `code_part`: Code

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CREATE > Code. Category: Create (SOLID). Changes the design (one undo step). Its undo step is named like "AI: Code". Needs nothing.

## What it does

Make a part from a short program, kept as one step of the timeline: best for parts with rules (rows, rings and honeycombs of features, shapes from formulas, families of sizes), where sketches would take many calls. The language looks like Python and is a small one of its own (no import, no files): READ get_help topic code ONCE before the first program; it has every word. In short: box(w, d, h) and cylinder(diameter, h) stand centred on z = 0, rectangle(w, d).extrude(h), a + b, a - b, .move(x=, y=, z=), .turn(angle, "x"), .repeat(n, x=), .fillet(r, "top"), thread("M6", 12), screw_hole("M4", 6, "flat"), nut_pocket("M4"), gear(24, 2), snap(12, 6), and at the end make(part). Numbers are mm (units("in") changes that) and degrees. param("width", 60, "mm") makes a value that the person, values and set_model_parameter can change later without touching the code; use it for every size that matters. body("Lid") and sketch("Outline") read the design as it is before this step, and the step follows them. The result is an ordinary solid: fillet, hole, pattern and the rest go on from it. A mistake answers with its line; nothing is made then.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `code` | string |  |  |  | the whole program, lines separated by \n |
| `step` | string |  |  |  | change this Code step (its id) instead of making one; what you leave out stays (get_step shows its program) |
| `values` | object |  |  |  | {name: value} of the program's params: a number (in the unit the program gives it), a formula of user parameters ("wall * 2"), true / false or a text |
| `operation` | `new_body` \| `join` \| `cut` \| `intersect` \| `new_component` |  | `"new_body"` |  | what it does with the bodies it touches |
| `body` | string |  |  |  | join, cut, intersect: only this body (default: every body it reaches) |
| `name` | string |  |  |  | the name of the new body (join, cut, intersect: of the step) |
| `saved` | string |  |  |  | instead of code: the name of one of the person's own saved programs |
| `scad` | string |  |  |  | instead of code: the text of an OpenSCAD file; the answer lists what could not be read |
| `save_as` | string |  |  |  | also save it among the person's own programs; only when they ask for it |
| `check` | boolean |  | `false` |  | true: only run it and say what it gives; the design stays as it is |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: give code (a new step) or step (one to change).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a rounded strip with a row of holes, its width changed from 60 to 80

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "code_part", "args": {"code": "w = param(\"width\", 60, \"mm\")\nn = param(\"holes\", 4, min=1, max=20)\npart = rectangle(w, 40, round=5).extrude(6)\npart -= cylinder(4, 6).move(x=-w / 2 + 6).repeat(n, x=(w - 12) / max(n - 1, 1))\nmake(part.fillet(1, \"top\"))", "values": {"width": 80}, "name": "Hole strip"}}
```

The answer:

```text
Done: AI: Code. Its id is 'Code1'. The program's part: 18708.3 mm3, 80 x 40 x 6 mm, 26 faces, its lowest corner at (-40, -20, 0). Values: width = 80 mm, holes = 4. code_part with step 'Code1' and values changes them. Bodies now: Hole strip: 18708.3 mm3, 80 x 40 x 6 mm from (-40, -20, 0).
```

## Example 2: a cover for a body that is there: 3 mm wider all round, 0.2 mm play; it follows when the body changes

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
{"tool": "code_part", "args": {"code": "plate = body(\"Body1\")\nw, d, h = plate.size()\nx, y, z = plate.center()\nlid = box(w + 6, d + 6, h + 2).move(x=x, y=y)\nmake(lid - box(w + 0.4, d + 0.4, h).move(x=x, y=y))", "name": "Cover"}}
```

The answer:

```text
Done: AI: Code. Its id is 'Code1'. The program's part: 12030.4 mm3, 66 x 46 x 12 mm, 11 faces, its lowest corner at (-3, -3, 0). It looks at body Body1: when that changes, the program runs again. Bodies now: Body1: 24000 mm3, 60 x 40 x 10 mm from (0, 0, 0); Cover: 12030.4 mm3, 66 x 46 x 12 mm from (-3, -3, 0).
```

## More argument examples

- a rounded plate with a row of holes:
  `{"code": "w = param(\"width\", 60, \"mm\")\nn = param(\"holes\", 4, min=1, max=20)\npart = rectangle(w, 40, round=5).extrude(6)\npart -= cylinder(4, 6).move(x=-w / 2 + 6).repeat(n, x=(w - 12) / max(n - 1, 1))\nmake(part.fillet(1, \"top\"))", "name": "Hole strip"}`
- the same plate, longer, six holes:
  `{"step": "Code1", "values": {"width": 90, "holes": 6}}`
- a ring of six holes cut into the body Lid:
  `{"code": "make(cylinder(3.4, 40).move(x=15).repeat_round(6))", "operation": "cut", "body": "Lid"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
