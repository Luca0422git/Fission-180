# `add_configuration_series`: Add a series of configurations

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CONFIGURE > Configuration Table > Add Series. Category: Parameters. Changes the design (one undo step). Its undo step is named like "AI: Add Configuration Series". Needs an open design.

## What it does

Many configurations in one call: a range of a size column (from, to, step, both ends in), a list of values of any column, and with several columns every combination of them (3 lengths x 2 materials: 6). Everything else is as in the active configuration. name is a pattern: {column} stands for its value (a size without its unit), {material}, {n} for the number; left out: the values. A combination the table has already is not made again and is told. preview: true answers the count, names and values and adds nothing. At most 500 a call, one undo step; the design itself stays as it is. The columns must be in the table (edit_configurations, add_columns).

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `series` (required) | array of objects |  |  | at least 1 item(s), at most 4 item(s) | the columns that vary; the last one changes fastest |
| `name` | string |  |  |  | the names' pattern, e.g. Arm {length} {material} |
| `preview` | boolean |  | `false` |  | tell what would be added, add nothing |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: series is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: three more thicknesses, 4 mm apart

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "edit_configurations", "args": {"action": "create"}},
  {"tool": "edit_configurations", "args": {"action": "add_columns", "columns": [{"kind": "size", "target": "Extrude1", "size": "Distance"}]}},
  {"tool": "edit_configurations", "args": {"action": "add", "name": "Thick"}}
]
```

The call:

```json
{"tool": "add_configuration_series", "args": {"series": [{"column": "d1", "from": 12, "to": 20, "step": 4}], "name": "Plate {d1}"}}
```

The answer:

```text
3 new configurations. They are: Plate 12, Plate 16, Plate 20. The body's size and place are as before.
```

## More argument examples

- 7 lengths:
  `{"series": [{"column": "length", "from": 50, "to": 200, "step": 25}], "name": "Arm {length}"}`
- what 2 lengths x 2 materials would add:
  `{"series": [{"column": "length", "values": [50, 100]}, {"column": "material", "values": ["PLA", "Steel"]}], "name": "Arm {length} {material}", "preview": true}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
