# `electronics_library_files`: Import or Export Parts

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > LIBRARY > More > Import, Export. Category: Electronics. Changes the design (one undo step), writes files. Its undo step is named like "AI: Import Library". Needs an open design.

## What it does

Library files of KiCad and EAGLE. look: what a .kicad_sym, .kicad_mod or .lbr, a .pretty folder or a folder of them has, and the license it states; also a part website's .zip with such files and a STEP file, which become one part. import: takes its symbols and footprints (names: only these) into the design's own library. license and source: only what the files or the person say; ask when they say nothing, or leave them out: the part then says 'not stated'. export: writes parts of the design (names; else all its own) into the folder path as a .kicad_sym, a .pretty folder and STEP files.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `action` (required) | `look` \| `import` \| `export` |  |  |  | what to do |
| `path` (required) | string |  |  |  | the file or folder (a full path) |
| `names` | array of strings |  |  | at least 1 item(s), at most 500 item(s) | only these |
| `license` | string |  |  |  | import: the license as its maker states it |
| `source` | string |  |  |  | import: who made it, where it is from |
| `replace` | boolean |  | `false` |  | import: instead of ones of the same name |
| `name` | string |  |  |  | export: the library's name (default: the design's) |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: action is missing; path is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a library that KiCad opens too; look and import take one in

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}}
]
```

The call:

```json
{"tool": "electronics_library_files", "args": {"action": "export", "path": "/home/me/fission180/parts", "names": ["LED 0805"], "name": "mine"}}
```

The answer:

```text
3 files are in /home/me/fission180/parts:
mine.kicad_sym
mine.3dshapes/LED_0805.step
mine.pretty/LED_0805.kicad_mod
The 3D models are STEP files in mine.3dshapes (without colours); the footprints name them with their full path.
```

## More argument examples

- what a library has:
  `{"action": "look", "path": "/home/me/parts/mine.kicad_sym"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
