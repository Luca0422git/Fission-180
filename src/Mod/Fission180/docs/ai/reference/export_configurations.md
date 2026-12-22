# `export_configurations`: Export configurations

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CONFIGURE > Export Configurations. Category: Import and export. Writes files. Needs an open design.

## What it does

Write configurations of the design to a file each, named <design>-<configuration>: all of them, or those named. The design stays on the configuration it shows. export writes the active one. Answers the files, and why one could not be made. Files that exist are not replaced unless the person agrees.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `folder` (required) | string |  |  |  | the folder to write into (a full path; made when missing) |
| `configurations` | array of strings |  |  | at least 1 item(s) | default: all |
| `format` | `STEP` \| `STL (Binary)` \| `STL (ASCII)` \| `3MF` \| `OBJ` \| `USDZ` |  | `"STEP"` |  | the file type |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence, then JSON with: `files`, `not_done`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: folder is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a STEP file of each configuration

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
{"tool": "export_configurations", "args": {"folder": "/home/me/fission180/plates"}}
```

The answer:

```text
{
 "files": [
  {
   "file": "/home/me/fission180/plates/Example-Example.step",
   "bytes": 6805
  },
  {
   "file": "/home/me/fission180/plates/Example-Thick.step",
   "bytes": 6805
  }
 ],
 "not_done": []
}
```

## More argument examples

- a STEP file of every configuration:
  `{"folder": "~/brackets"}`
- one of them:
  `{"folder": "~/prints", "configurations": ["Long"], "format": "3MF"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
