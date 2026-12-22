# `find_design`: Find design

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: UTILITIES > Find Design (or right-click the component or the Derive). Category: Designs and files. Changes the design (one undo step). Its undo step is named like "AI: Find design". Needs an open design.

## What it does

Designs the active one inserts or derives from whose file is not where it was (moved or renamed outside Fission 180; list_designs shows them as designs_not_found). Without path: lists them with the files each may be now (same_file: the very bytes it had). With path: the parts that used the missing design follow that file from now on, as one Undo step; a file that is another design is refused.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `missing` | string |  |  |  | which one, when several are missing: its name or its old path |
| `path` | string |  |  |  | full path of the design file it is now |

## Answer

A plain sentence, then JSON with: `designs_not_found`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: are inserted or derived designs missing, and where may they be

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "save_as", "args": {"path": "/home/me/fission180/plate.FCStd"}}
]
```

The call:

```json
{"tool": "find_design", "args": {}}
```

The answer:

```text
{
 "designs_not_found": []
}
```

## More argument examples

- what is missing, and where it may be:
  `{}`
- Wheel is there now:
  `{"missing": "Wheel", "path": "/home/me/parts/Wheel.FCStd"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
