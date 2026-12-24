# `my_library`: My Library

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: INSERT > My Library, and Add to My Library in the browser. Category: Import and export. Changes the design (one undo step). Its undo step is named like "AI: My Library". Needs nothing.

## What it does

The person's own parts, kept for every design (a folder of theirs). search: by name, size, supplier or part number (empty: all of them). Look here before drawing a bought part. insert: a copy of a part as a component of the active design, at a point; the same part again is another occurrence of the first. add: a STEP, IGES or FCStd file, or a component or body of the design, into the library. edit: another name, category or facts for a part of theirs (taking one out is the person's: the window asks first). supplier, number, link and license: only what the person or the file says, never a guess (left out: 'not stated'). Fission 180 downloads nothing: the person gets a supplier's file in their own browser. Standard screws, nuts and bearings that search answers are made by insert_hardware.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `action` (required) | `search` \| `insert` \| `add` \| `edit` |  |  |  | what to do |
| `search` | string |  |  |  | search: the words, a size or a part number |
| `part` | string |  |  |  | insert, edit: the part's name, or the key search answered |
| `at` | array of 3 number or strings |  |  |  | insert: where its origin goes [x, y, z] (default: the design's origin) |
| `path` | string |  |  |  | add: the file (a full path) |
| `component` | string |  |  |  | add: a component or a body of this design (its id or name) |
| `name` | string |  |  |  | add: the part's name (default: the file's or the component's) |
| `category` | string |  |  |  | search: only in this one; add: where it goes, as Fasteners or Fasteners/Metric (default: Other) |
| `supplier` | string |  |  |  | add: who sells it |
| `number` | string |  |  |  | add: the supplier's part number |
| `link` | string |  |  |  | add: its web page |
| `license` | string |  |  |  | add: as its maker states it |
| `words` | string |  |  |  | add: more words to find it by |

## Answer

A plain sentence, then JSON with: `key`, `name`, `category`, `kind`, `source`, `parts`. The example below shows a real one.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: action is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: keep a part of this design for the others

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [30, 20, 4]}]}},
  {"tool": "hole", "args": {"sketch": "Sketch2", "diameter": 8, "through_all": true}}
]
```

The call:

```json
{"tool": "my_library", "args": {"action": "add", "component": "Body1", "name": "Mounting plate", "category": "Brackets"}}
```

The answer:

```text
Mounting plate is in My Library (key mech:Brackets/Mounting plate.FCStd). The design is not changed.
{"key":"mech:Brackets/Mounting plate.FCStd","name":"Mounting plate","category":"Brackets","kind":"mechanical","source":"Example"}
```

## Example 2: is there one already?

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [30, 20, 4]}]}},
  {"tool": "hole", "args": {"sketch": "Sketch2", "diameter": 8, "through_all": true}},
  {"tool": "my_library", "args": {"action": "add", "component": "Body1", "name": "Mounting plate", "category": "Brackets"}}
]
```

The call:

```json
{"tool": "my_library", "args": {"action": "search", "search": "plate"}}
```

The answer:

```text
9 found, 1 of them the person's own.
{"parts":[
{"key":"mech:Brackets/Mounting plate.FCStd","name":"Mounting plate","category":"Brackets","kind":"mechanical","source":"Example"},
{"key":"elec:fission|Mounting hole M2","name":"Mounting hole M2","category":"Marks","kind":"electronic","license":"LGPL-2.1-or-later, free to use in your own designs","insert_with":"electronics_schematic"},
{"key":"elec:fission|Mounting hole M2 with pad","name":"Mounting hole M2 with pad","category":"Marks","kind":"electronic","license":"LGPL-2.1-or-later, free to use in your own designs","insert_with":"electronics_schematic"},
{"key":"elec:fission|Mounting hole M2.5","name":"Mounting hole M2.5","category":"Marks","kind":"electronic","license":"LGPL-2.1-or-later, free to use in your own designs","insert_with":"electronics_schematic"},
{"key":"elec:fission|Mounting hole M2.5 with pad","name":"Mounting hole M2.5 with pad","category":"Marks","kind":"electronic","license":"LGPL-2.1-or-later, free to use in your own designs","insert_with":"electronics_schematic"},
{"key":"elec:fission|Mounting hole M3","name":"Mounting hole M3","category":"Marks","kind":"electronic","license":"LGPL-2.1-or-later, free to use in your own designs","insert_with":"electronics_schematic"},
{"key":"elec:fission|Mounting hole M3 with pad","name":"Mounting hole M3 with pad","category":"Marks","kind":"electronic","license":"LGPL-2.1-or-later, free to use in your own designs","insert_with":"electronics_schematic"},
{"key":"elec:fission|Mounting hole M4","name":"Mounting hole M4","category":"Marks","kind":"electronic","license":"LGPL-2.1-or-later, free to use in your own designs","insert_with":"electronics_schematic"},
{"key":"elec:fission|Mounting hole M4 with pad","name":"Mounting hole M4 with pad","category":"Marks","kind":"electronic","license":"LGPL-2.1-or-later, free to use in your own designs","insert_with":"electronics_schematic"}]}
```

## Example 3: a copy of it in another design, one undo step

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 10, "geometry": [{"circle": [30, 20, 4]}]}},
  {"tool": "hole", "args": {"sketch": "Sketch2", "diameter": 8, "through_all": true}},
  {"tool": "my_library", "args": {"action": "add", "component": "Body1", "name": "Mounting plate", "category": "Brackets"}},
  {"tool": "new_design", "args": {"name": "Robot"}}
]
```

The call:

```json
{"tool": "my_library", "args": {"action": "insert", "part": "Mounting plate", "at": [0, 0, 50]}}
```

The answer:

```text
Inserted Mounting plate from My Library as component 'Mounting plate' (id 'Component'), in the design from [0, 0, 50] to [60, 40, 60].
```

## More argument examples

- is there one already?:
  `{"action": "search", "search": "m5 cap screw"}`
- a copy, there:
  `{"action": "insert", "part": "91290A228", "at": [10, 20, 5]}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
