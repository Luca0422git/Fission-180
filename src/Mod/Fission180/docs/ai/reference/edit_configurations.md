# `edit_configurations`: Edit configurations

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CONFIGURE > Create Configured Design, Configuration Table; browser > Switch Configuration. Category: Parameters. Changes the design (one undo step). Its undo step is named like "AI: Configurations (add)". Needs an open design.

## What it does

Make and change the variants of one design, kept in a table (Fusion's Configurations). action: create (the table, with one configuration called name: the design as it is; with columns too, those at once) | add_columns (what differs between the configurations: columns of kind parameter (target: a user parameter's name), size (target: a step, size: its label, e.g. Distance, as list_parameters says), suppress (target: a step or component), visibility (a body or component), material or appearance (a body), insert (a component inserted from a design with configurations: which of them each row has), part_number or description (of the configuration itself, no target), sheet_metal_rule (a body), plastic_rule (a component, or no target: the design), joint_limit (a joint, size: angle.min, angle.max, angle.rest, slide.min, slide.max or slide.rest), joint_position (where a joint stands: size angle or slide), hole_size (a tapped, clearance or pipe hole: M6x1, M6, 1/8 NPT), thread_size (a Thread step), text (the words of a sketch's text)) | remove_column | move_column (to position, 1 is the first of its table) | add (a new configuration called name, a copy of the active one, with values) | duplicate | set (values of one configuration) | activate (the design becomes it) | rename | move (to position, 1 is the top one below the original) | delete | switch (a component that shows a configuration of another design shows another one). values: {column: value}, the column by its id or name; a size is a number in mm / degrees or text (a formula or a value with its unit), a parameter that holds a text takes that text, suppress and visibility take true / false (suppressed, shown), material, appearance and the rules a name of the libraries, a joint_limit null (off) or a size, insert a configuration's name of the inserted design. Only the active configuration changes the design; a size that would break it is refused with the reason. Values changed with other tools belong to the active configuration. The first configuration cannot be moved or deleted. One undo step a call. Columns that change together: edit_theme_tables. To insert one into another design: import_file with configuration.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `action` (required) | `create` \| `add_columns` \| `remove_column` \| `move_column` \| `add` \| `duplicate` \| `set` \| `activate` \| `rename` \| `move` \| `delete` \| `switch` |  |  |  | what to do |
| `configuration` | string |  |  |  | the configuration's name |
| `name` | string |  |  |  | create: the first one's name; add: the new one's; rename: the new name |
| `values` | object |  |  |  | {column id or name: value} |
| `columns` | array of objects |  |  | at least 1 item(s) | create, add_columns: what differs |
| `column` | string |  |  |  | remove_column, move_column: the column's id or name |
| `position` | integer |  |  | >= 1 | move: 1 is right below the original one; move_column: 1 is the first column |
| `component` | string |  |  |  | switch: the component's id |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: action is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a third variant, 4 mm thick (the design does not change)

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
{"tool": "edit_configurations", "args": {"action": "add", "name": "Thin", "values": {"c2": 4}}}
```

The answer:

```text
Added the configuration 'Thin'. The body's size and place are as before.
```

## Example 2: the design becomes a configuration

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
{"tool": "edit_configurations", "args": {"action": "activate", "configuration": "Thick"}}
```

The answer:

```text
Thick is the active configuration. The body's size and place are as before.
```

## More argument examples

- make the design a configured one:
  `{"action": "create"}`
- the design as it is becomes Short, with a column for its width; then add:
  `{"action": "create", "name": "Short", "columns": [{"kind": "parameter", "target": "width"}]}`
- the width and a fillet differ:
  `{"action": "add_columns", "columns": [{"kind": "parameter", "target": "width"}, {"kind": "suppress", "target": "Fillet1"}]}`
- a 60 mm wide variant:
  `{"action": "add", "name": "Long", "values": {"width": 60}}`
- show it:
  `{"action": "activate", "configuration": "Long"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
