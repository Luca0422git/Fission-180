# `drawing_sheet`: Drawing sheet

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: DRAWING > the Sheet Bar (+, right-click a sheet: New Sheet, Rename, Delete, Move, Sheet Settings, Document Settings). Category: Drawings. Changes the design (one undo step). Its undo step is named like "AI: Add sheet". Needs a drawing.

## What it does

A drawing's sheets: action add (a new empty sheet with the same size, standard and title block: at the end, or at index, called name; it numbers its title block 2 / 2...; with bodies it gets their automatic views, with dimensions true also their sizes: one call per part makes the workshop's sheets), rename (name), move (to index, 0 = first) or delete (the sheet and everything on it; the last sheet of a drawing stays: delete the drawing with modify_drawing) or settings (standard and / or sheet, the size of that one sheet; its views stay in place) or document_settings (of the whole drawing: text_height and line_width in mm on the paper, projection, precision, zeros, units, alternate_units; a dimension's own settings go first). Each sheet has its own id: give it as drawing to add_drawing_view and the other tools to work on it. Answers the sheets in order.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `action` (required) | `add` \| `rename` \| `move` \| `delete` \| `settings` \| `document_settings` |  |  |  |  |
| `drawing` | string |  |  |  | the drawing (add) or the sheet (rename, move, delete, settings) |
| `standard` | `ISO` \| `ASME` |  |  |  | settings: this sheet's standard |
| `sheet` | string |  |  |  | settings: this sheet's size, A4..A0 (ISO) or A..E (ASME) |
| `name` | string |  |  |  | the sheet's name (add, rename) |
| `bodies` | array of strings |  |  | at least 1 item(s) | add: the parts the new sheet shows |
| `dimensions` | boolean |  |  |  | add with bodies: the sizes a workshop needs |
| `index` | integer |  |  | >= 0 | add / move: its place, 0 = first |
| `text_height` | number or string |  |  | > 0 | notes, dimensions and symbols, mm (3.5) A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `line_width` | number or string |  |  | > 0 | visible edges, mm (0.5); thin lines are half A text with its unit is taken too ("1 1/2 in", "3/4 in", "38 mm"); without a unit it is in the design's units. |
| `projection` | `first_angle` \| `third_angle` \| `by_standard` |  |  |  |  |
| `precision` | `Default` \| `0` \| `0.1` \| `0.12` \| `0.123` \| `0.1234` \| `0.12345` \| `0.123456` \| `0.1234567` \| `0.12345678` |  |  |  | every length's decimals |
| `inch_fractions` | `off` \| `1/2` \| `1/4` \| `1/8` \| `1/16` \| `1/32` \| `1/64` |  |  |  | an inch drawing's lengths as 1 3/8 |
| `dimension_text` | `by_standard` \| `aligned` \| `level` |  |  |  | ISO / ASME way |
| `angular_precision` | `Default` \| `0` \| `0.1` \| `0.12` \| `0.123` \| `0.1234` \| `0.12345` \| `0.123456` \| `0.1234567` \| `0.12345678` |  |  |  | every angle's decimals |
| `leading_zeros` | boolean |  |  |  | 0.5, not .5 |
| `trailing_zeros` | boolean |  |  |  | 2.50, not 2.5 |
| `show_units` | boolean |  |  |  | 12 mm, not 12 |
| `alternate_units` | boolean |  |  |  | the other unit too, in brackets: 25.4 [1] |
| `alternate_precision` | `Default` \| `0` \| `0.1` \| `0.12` \| `0.123` \| `0.1234` \| `0.12345` \| `0.123456` \| `0.1234567` \| `0.12345678` |  |  |  | the other unit's decimals |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without a drawing: `The design has no drawing yet: call create_drawing first.`
- Called without arguments, the arguments are refused before anything runs: `Not done: action is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a second sheet

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [30, 20, 4]}]}},
  {"tool": "hole", "args": {"sketch": "Sketch2", "diameter": 8, "through_all": true}},
  {"tool": "create_drawing", "args": {"base_view": "Front", "projected": ["Top", "Right"]}}
]
```

The call:

```json
{"tool": "drawing_sheet", "args": {"action": "add"}}
```

The answer:

```text
Done: sheet 'Sheet 2' (id 'Drawing001') added. Sheets: 1. Sheet 1 (id 'Drawing'); 2. Sheet 2 (id 'Drawing001').
```

## More argument examples

- a second sheet for the details:
  `{"action": "add"}`
- a sheet with one part, drawn and dimensioned:
  `{"action": "add", "name": "Arm", "bodies": ["Extrude1"], "dimensions": true}`
- that sheet as an A4:
  `{"action": "settings", "drawing": "Drawing001", "sheet": "A4"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
