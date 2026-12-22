# `sheet_metal_rule`: Sheet metal rule

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SHEET METAL > MODIFY > Sheet Metal Rules. Category: Sheet metal. Changes the design (one undo step). Its undo step is named like "AI: Sheet metal rule Steel 0.5". Needs an open design.
It builds the design step(s) `sf_sheet_rule` (the golden models' step language).

## What it does

Add or change a sheet metal rule In This Design (Fusion's Sheet Metal Rules): thickness, bend radius, K factor, gaps and reliefs of every flange, bend and flat pattern of a body following it. rule: its name. from: start from another rule (library or design); without it the design's rule of that name changes (or one is made from Steel (mm)). set: {field: value} (the fields of the set argument; lengths in the rule's units, text in Thickness, "Thickness * 2", or a parameter, which the rule then follows). active: the rule new flanges start with. bodies: sheet metal bodies that follow it from now on (they rebuild). delete: removes the design rule (refused while a body follows it, for the active rule and the last one). Bodies following an edited rule rebuild. Fission 180's library rules: Steel (mm), Stainless Steel (mm), Aluminum (mm), Copper (mm), Steel (in), Stainless Steel (in), Aluminum (in), Copper (in) (Steel (mm): 1 mm thick, Aluminum (mm): 1.5 mm; bend radius = Thickness, K factor 0.44), plus the design's own (sheet_metal_rule makes them). Answers what was set with the thickness, radius and K factor (every field with rule alone) and the design's rules.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `rule` (required) | string |  |  |  | the rule's name |
| `from` | string |  |  |  | start from this rule (library or design) |
| `set` | object |  |  |  | the rule's fields to set |
| `set.units` | `mm` \| `in` |  |  |  | only for a new rule |
| `set.thickness` | number or string |  |  |  | a number in the rule's units, an expression in Thickness, or a parameter's name or formula (the rule then follows it) |
| `set.bend_radius` | number or string |  |  |  | a number in the rule's units, an expression in Thickness, or a parameter's name or formula (the rule then follows it) |
| `set.k_factor` | number | 0..1 |  |  | 0..1: where the neutral fibre lies in the thickness |
| `set.miter_gap` | number or string |  |  |  | a number in the rule's units, an expression in Thickness, or a parameter's name or formula (the rule then follows it) |
| `set.bend_relief_shape` | `straight` \| `tear` \| `round` |  |  |  |  |
| `set.bend_relief_width` | number or string |  |  |  | a number in the rule's units, an expression in Thickness, or a parameter's name or formula (the rule then follows it) |
| `set.bend_relief_depth` | number or string |  |  |  | a number in the rule's units, an expression in Thickness, or a parameter's name or formula (the rule then follows it) |
| `set.bend_relief_remnant` | number or string |  |  |  | a number in the rule's units, an expression in Thickness, or a parameter's name or formula (the rule then follows it) |
| `set.corner_relief_2bend_shape` | `round` \| `square` \| `tear` \| `trim_to_bend` \| `linear_weld` \| `arc_weld` \| `laser_weld` |  |  |  |  |
| `set.corner_relief_2bend_placement` | `intersection` \| `tangent` |  |  |  |  |
| `set.corner_relief_2bend_size` | number or string |  |  |  | a number in the rule's units, an expression in Thickness, or a parameter's name or formula (the rule then follows it) |
| `set.corner_relief_3bend_shape` | `no_replacement` \| `intersection` \| `full_round` \| `round_with_radius` |  |  |  |  |
| `set.corner_relief_3bend_radius` | number or string |  |  |  | a number in the rule's units, an expression in Thickness, or a parameter's name or formula (the rule then follows it) |
| `active` | boolean |  | `false` |  | make it the active rule |
| `bodies` | array of strings |  |  | at least 1 item(s) | sheet metal bodies that take this rule |
| `delete` | boolean |  | `false` |  | delete this design rule |

## Answer

A plain sentence, then JSON with: `rule`, `active_rule`, `design_rules`, `sheet_metal_bodies`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: rule is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a 0.5 mm steel rule, the one the next flanges start with

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "sheet_metal_rule", "args": {"rule": "Steel 0.5", "from": "Steel (mm)", "set": {"thickness": 0.5}, "active": true}}
```

The answer:

```text
Done: AI: Sheet metal rule Steel 0.5. No solid body yet.
{"rule":{"name":"Steel 0.5",
"units":"mm",
"thickness":"0.5",
"bend_radius":"Thickness",
"k_factor":"0.44",
"unfold_rule":"k_factor",
"miter_gap":"Thickness",
"bend_relief_shape":"round",
"bend_relief_width":"Thickness",
"bend_relief_depth":"Thickness / 2",
"bend_relief_remnant":"Thickness * 2",
"corner_relief_2bend_shape":"round",
"corner_relief_2bend_placement":"intersection",
"corner_relief_2bend_size":"Thickness * 4",
"corner_relief_3bend_shape":"round_with_radius",
"corner_relief_3bend_radius":"Thickness * 4",
"in_mm":{"thickness":0.5,"bend_radius":0.5,"miter_gap":0.5,"bend_relief_width":0.5,"bend_relief_depth":0.25,"bend_relief_remnant":1,"corner_relief_2bend_size":2,"corner_relief_3bend_radius":2}},
"active_rule":"Steel 0.5",
"design_rules":["Steel (mm)","Steel 0.5"],
"sheet_metal_bodies":[]}
```

## More argument examples

- a 0.5 mm steel rule, active for the next flanges:
  `{"rule": "Steel 0.5", "from": "Steel (mm)", "set": {"thickness": 0.5, "bend_radius": "Thickness"}, "active": true}`
- the tray made of 1.5 mm aluminium instead (wave 8):
  `{"rule": "Aluminum (mm)", "bodies": ["Flange1"]}`
- a rule no body uses any more, deleted:
  `{"rule": "Steel 0.5", "delete": true}`

## See also

- Recipe: [a laser-cut sheet metal bracket and its flat pattern (SHEET METAL)](fission180://docs/recipes/laser-cut-bracket.md)
- Recipe: [a sheet metal box with a lid, and the flat pieces of both (SHEET METAL)](fission180://docs/recipes/sheet-box-with-lid.md)
- Golden models built with its steps (read one with docs_read golden/<id>): `sheetmetal_base_flange_side2_rule`, `sheetmetal_rule_edit_recomputes`, `sheetmetal_smm_corner_closure_rule_square`, `sm_flat_k_factor`, `sm_flat_lofted_brake_k_factor`, `sm_flat_moved_body`, `sm_flat_thickness_change`, `sm_flat_thickness_follow`, `sm_flat_weld_rule`
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
