# `set_sketch_dimension`: Set sketch dimension

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SKETCH > double-click a dimension (or MODIFY > Change Parameters, Model Parameters). Category: Sketch. Changes the design (one undo step). Its undo step is named like "AI: base.width = 80". Needs an open design.
It builds the design step(s) `edit` (the golden models' step language).

## What it does

Change a sketch dimension: by its name (rectangles made by create_sketch with a name have <name>.width, <name>.height, <name>.x, <name>.y; circles <name>.diameter, <name>.x, <name>.y; any dimension also by the name Change Parameters gives it, d7, get_sketch's parameter) or by its index (get_sketch). value in mm / degrees, or expression (a formula with parameters; an empty expression removes the formula). Everything built from the sketch updates; steps that break are named in the answer. set: several dimensions of the sketch at once, [{constraint or index, value or expression}, ...]: one call, one rebuild, one undo step.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `constraint` | string |  |  |  | the dimension's name, e.g. base.width or d7 |
| `index` | integer |  |  | >= 0 | the constraint's index (get_sketch) |
| `value` | number or string |  |  |  | mm or degrees |
| `expression` | string |  |  |  | a formula, e.g. width * 2 |
| `sketch` (required) | string |  |  |  | the sketch |
| `keep_through` | boolean |  | `false` |  | holes and cuts that went through still do |
| `set` | array of objects |  |  | at least 1 item(s) | several dimensions at once |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: sketch is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.
- A constraint or dimension that conflicts with the sketch, or that the sketch already says, is not added (a new value it cannot take is not set): the answer names the constraints it fights or repeats, as the sketch tools do in the window (`Vertical: not added, it conflicts with the 50 mm dimension 'len' (constraint 1 of Sketch1: ...).`, `..., the 50 mm dimension 'len' already makes it so ...`, `That value does not fit: it conflicts with ...`). See [sketches](fission180://docs/sketches.md#constraints-and-dimensions).

## Example 1: make the plate 80 mm wide (the extrude follows)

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
{"tool": "set_sketch_dimension", "args": {"sketch": "Sketch1", "constraint": "base.width", "value": 80}}
```

The answer:

```text
Done: base.width = 80.00 mm (was 60.00 mm). Bodies now: Body1: 32000 mm3, 80 x 40 x 10 mm from (0, 0, 0).
```

## More argument examples

- make the rectangle 60 mm wide:
  `{"sketch": "Sketch1", "constraint": "base.width", "value": 60}`
- both sizes in one rebuild:
  `{"sketch": "Sketch1", "set": [{"constraint": "base.width", "value": 60}, {"constraint": "base.height", "value": 35}]}`

## See also

- Recipe: [parametric mounting plate](fission180://docs/recipes/parametric-plate.md)
- Recipe: [rebuild a part that has no timeline (reverse engineering)](fission180://docs/recipes/reverse-engineer.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `blend_fillet_edit_radius`, `bodies_combine_follows_tool`, `book_thread_face_offset`, `boundary_fill_box_one_cell`, `comp_paste_instance_follows`, `comp_paste_new_independent`, `deep_edit_flange`, `deep_edit_motor_bracket`, `deep_edit_pi5_case`, `edit_extrude_then_shell`, `edit_fillet_radius`, `edit_pattern_count` and 28 more
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
