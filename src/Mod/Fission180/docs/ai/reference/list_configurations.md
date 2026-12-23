# `list_configurations`: List configurations

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CONFIGURE > Configuration Table. Category: Parameters. Read-only. Needs an open design.

## What it does

The variants (configurations) of the design: each one's name, whether it is the active one (the one the design shows now) and its values by column; the columns with their id, kind and name; off_with: steps that are off in it because one they stand on is suppressed; the theme tables (columns that change together) with their themes, each one's values and the configurations that use it; and the components here that show a configuration of another design. A design without a table answers configured: false (edit_configurations, action create, makes it).

## Arguments

No arguments.

## Answer

A plain sentence, then JSON with: `configured`, `columns`, `configurations`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: every configuration with its values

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
{"tool": "list_configurations", "args": {}}
```

The answer:

```text
{"configured":true,
"columns":[{"id":"c2","kind":"size","name":"d1 (Extrude 1 Distance)","target":"Extrude1"}],
"configurations":[{"name":"Example","active":true,"values":{"d1 (Extrude 1 Distance)":"10 mm"}},{"name":"Thick","active":false,"values":{"d1 (Extrude 1 Distance)":"10 mm"}}]}
```

## More argument examples

- every configuration with its values:
  `{}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
