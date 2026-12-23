# `edit_theme_tables`: Edit theme tables

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CONFIGURE > Configuration Table > right-click > Create Theme Table, Move to. Category: Parameters. Changes the design (one undo step). Its undo step is named like "AI: Theme Tables (make)". Needs an open design.

## What it does

A theme table holds columns of the configuration table that change together (a finish: colour and roughness; a size class: width, height and screw): its rows are themes, and each configuration names the theme it uses instead of every value. action: make (a theme table called name from columns; configurations with the same values share a theme) | move_in (a column into a theme table) | move_out (a column back to the main table; every configuration keeps its value) | rename | remove (the theme table and its columns) | add_theme (a theme called name, a copy of the theme like, else of the active configuration's, with values) | set_theme (values of a theme: every configuration that uses it follows) | rename_theme | delete_theme (one that no configuration uses) | use (configuration takes theme). Materials and appearances have a theme table of their own from the start. values as in edit_configurations; list_configurations shows the theme tables. One undo step a call.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `action` (required) | `make` \| `move_in` \| `move_out` \| `rename` \| `remove` \| `add_theme` \| `set_theme` \| `rename_theme` \| `delete_theme` \| `use` |  |  |  | what to do |
| `theme_table` | string |  |  |  | the theme table's name (or id) |
| `theme` | string |  |  |  | the theme's name |
| `name` | string |  |  |  | make, rename: the table's name; add_theme, rename_theme: the theme's |
| `columns` | array of strings |  |  | at least 1 item(s) | make: the columns |
| `column` | string |  |  |  | move_in, move_out: the column's id or name |
| `configuration` | string |  |  |  | use: the configuration's name |
| `like` | string |  |  |  | add_theme: the theme to copy |
| `values` | object |  |  |  | {column id or name: value}, columns of this theme table |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: action is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the column moves into a theme table; every configuration keeps its value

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
{"tool": "edit_theme_tables", "args": {"action": "make", "columns": ["c2"], "name": "Thickness"}}
```

The answer:

```text
The theme table 'Thickness' is made. The body's size and place are as before.
```

## More argument examples

- width and height are chosen together:
  `{"action": "make", "columns": ["width", "height"], "name": "Size class"}`
- one more size class:
  `{"action": "add_theme", "theme_table": "Size class", "name": "Large", "values": {"width": 80, "height": 30}}`
- the configuration Long takes it:
  `{"action": "use", "configuration": "Long", "theme_table": "Size class", "theme": "Large"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
