# `import_configuration_table`: Import the configuration table

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CONFIGURE > Configuration Table > Spreadsheet > Import from a Spreadsheet. Category: Parameters. Changes the design (one undo step). Its undo step is named like "AI: Import Configuration Table". Needs an open design.

## What it does

Read a spreadsheet (.xlsx, .csv) back into the configuration table: a column headed Configuration names the lines, the other headings are the table's columns as export_configuration_table writes them. preview: true only answers what would change, what is new, what is renamed and what cannot be read (line, column, reason). Else the readable part is taken over, in one undo step, and what could not be read stays as it was and is told under not_read. Configurations and columns that are not in the file stay, unless delete_missing. A line with a new name is a new configuration; an empty cell in it takes the active configuration's value.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `path` (required) | string |  |  |  | the file (a full path) |
| `preview` | boolean |  | `false` |  | tell what would change, change nothing |
| `delete_missing` | boolean |  | `false` |  | delete the configurations the file has no line for (never the original one) |

## Answer

A plain sentence, then JSON with: `summary`, `changes`, `done`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: path is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: what a file would change; nothing is done yet

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "edit_configurations", "args": {"action": "create"}},
  {"tool": "edit_configurations", "args": {"action": "add_columns", "columns": [{"kind": "size", "target": "Extrude1", "size": "Distance"}]}},
  {"tool": "edit_configurations", "args": {"action": "add", "name": "Thick", "values": {"d1": 15}}},
  {"tool": "export_configuration_table", "args": {"path": "/home/me/fission180/plates.csv"}},
  {"tool": "edit_configurations", "args": {"action": "set", "configuration": "Thick", "values": {"d1": 20}}}
]
```

The call:

```json
{"tool": "import_configuration_table", "args": {"path": "/home/me/fission180/plates.csv", "preview": true}}
```

The answer:

```text
{"summary":"1 value changes in 1 configuration.","changes":[{"configuration":"Thick","column":"d1 (Extrude 1 Distance)","old":"20 mm","new":"15 mm"}],"done":false}
```

## More argument examples

- what the file would change:
  `{"path": "~/brackets.xlsx", "preview": true}`
- take it over:
  `{"path": "~/brackets.xlsx"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
