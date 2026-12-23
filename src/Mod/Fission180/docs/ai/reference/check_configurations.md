# `check_configurations`: Check configurations

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > CONFIGURE > Configuration Table > Check All. Category: Parameters. Read-only. Needs an open design.

## What it does

Build every configuration (or those named) aside, on a copy: the design is not touched and stays on the one it shows. For each: can_be_built, else why (the step that fails and the reason), its volume, mass, size (the box around all shown bodies) and number of bodies. Use it after changing the table or the design, before an export, and to compare variants.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `configurations` | array of strings |  |  | at least 1 item(s) | default: all |

## Answer

A plain sentence, then JSON with: `summary`, `configurations`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: each one built aside and measured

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
{"tool": "check_configurations", "args": {}}
```

The answer:

```text
{"summary":"2 of 2 configurations can be built.",
"configurations":[
{"configuration":"Example","can_be_built":true,"volume_mm3":24000,"mass_g":189.6,"size_mm":[60,40,10],"bodies":1},
{"configuration":"Thick","can_be_built":true,"volume_mm3":24000,"mass_g":189.6,"size_mm":[60,40,10],"bodies":1}]}
```

## More argument examples

- every configuration, built and measured:
  `{}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
