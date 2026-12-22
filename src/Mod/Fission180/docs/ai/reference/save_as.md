# `save_as`: Save as

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: File > Save As. Category: Designs and files. Writes files. Needs an open design.

## What it does

Save the design under a new name (a full path ending in .FCStd); the design then lives there. With component: a copy of that component as a design of its own (Save Copy As); the open design stays. Replacing an existing file must be confirmed by the person.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `path` (required) | string |  |  |  | full path ending in .FCStd |
| `component` | string |  |  |  | only this component, by its id |
| `overwrite` | boolean |  | `false` |  | replace a file that is already there (left out: such a file is refused, naming it; nobody is asked) |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: path is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: save under a new name

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}}
]
```

The call:

```json
{"tool": "save_as", "args": {"path": "/home/me/fission180/bracket.FCStd"}}
```

The answer:

```text
Saved as /home/me/fission180/bracket.FCStd.
```

## More argument examples

- a copy under a new name:
  `{"path": "/home/me/designs/bracket-v2.FCStd"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
