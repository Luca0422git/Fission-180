# `export_configuration_table`: Export the configuration table

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CONFIGURE > Configuration Table > Spreadsheet > Export to a Spreadsheet. Category: Parameters. Writes files. Needs an open design.

## What it does

Write the configuration table to a spreadsheet (.xlsx, or .csv): a line per configuration, a column per aspect, theme tables spelled out, the unit of a size in its heading (length (mm)), formulas and sizes in another unit as text, the ID of each line last. A person changes it in Excel, LibreOffice or Google Sheets and import_configuration_table reads it back. The design's parts themselves: export_configurations.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `path` (required) | string |  |  |  | the file (a full path ending in .xlsx or .csv) |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence, then JSON with: `path`, `configurations`, `columns`, `bytes`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: path is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the table as a spreadsheet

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
{"tool": "export_configuration_table", "args": {"path": "/home/me/fission180/plates.xlsx"}}
```

The answer:

```text
{"path":"/home/me/fission180/plates.xlsx","configurations":2,"columns":1,"bytes":2336}
```

## More argument examples

- the table as a spreadsheet:
  `{"path": "~/brackets.xlsx"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
