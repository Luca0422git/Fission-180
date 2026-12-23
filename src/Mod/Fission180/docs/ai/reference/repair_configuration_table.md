# `repair_configuration_table`: Repair the configuration table

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CONFIGURE > Configuration Table (of a design whose table is damaged). Category: Parameters. Changes the design (one undo step). Its undo step is named like "AI: Repair Configuration Table". Needs an open design.

## What it does

Put a damaged configuration table right (list_configurations answers configured: false and edit_configurations says it is damaged): every configuration, column and value that is whole is kept, the answer lists what is lost and what stands there instead. preview: true only tells. One undo step. A table made by a newer Fission 180 is not damaged and is left alone.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `preview` | boolean |  | `false` |  | tell what would be kept and lost, change nothing |

## Answer

A plain sentence, then JSON with: `done`, `kept`, `lost`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a design whose table lost a value and its end: what can be kept

Starting from this design (made by these calls):

```json
[
  {"tool": "open_design", "args": {"path": "/home/me/fission180/plates.FCStd"}}
]
```

The call:

```json
{"tool": "repair_configuration_table", "args": {"preview": true}}
```

The answer:

```text
{"done":false,
"kept":"3 configurations, 1 column: Plates, Thick, Thin.",
"lost":["The text of the table is damaged: only its whole pieces are read.","Thick, d1 (Extrude 1 Distance): lost, it has 10 mm now, as the design."]}
```

## More argument examples

- what could be kept:
  `{"preview": true}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
