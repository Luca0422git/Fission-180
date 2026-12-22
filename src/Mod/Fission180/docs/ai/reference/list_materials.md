# `list_materials`: List materials

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SOLID > MODIFY > Physical Material / Appearance (libraries). Category: Modify. Read-only. Needs nothing.

## What it does

List Fission 180's physical materials (key, name, density kg/m3, group) and appearances (key, name, colour), for physical_material and appearance.

## Arguments

No arguments.

## Answer

A plain sentence, then JSON with: `materials`, `appearances`. The example below shows a real one.

## Errors

- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: materials and appearances

Starting from Fission 180 with no design open.

The call:

```json
{"tool": "list_materials", "args": {}}
```

The answer:

```text
{"materials":[
{"key":"steel","name":"Steel","group":"Metal","density_kg_m3":7900},
{"key":"stainless","name":"Stainless Steel","group":"Metal","density_kg_m3":7800},
{"key":"iron","name":"Iron","group":"Metal","density_kg_m3":7874},
{"key":"aluminium","name":"Aluminium","group":"Metal","density_kg_m3":2700},
{"key":"aluminium_6061","name":"Aluminium 6061","group":"Metal","density_kg_m3":2700},
{"key":"aluminium_almg3","name":"Aluminium AlMg3 (5754)","group":"Metal","density_kg_m3":2700},
{"key":"copper","name":"Copper","group":"Metal","density_kg_m3":8960},
{"key":"titanium","name":"Titanium","group":"Metal","density_kg_m3":4430},
{"key":"abs","name":"ABS Plastic","group":"Plastic","density_kg_m3":1060},
{"key":"pla","name":"PLA","group":"Plastic","density_kg_m3":1240},
{"key":"pet","name":"PET / PETG","group":"Plastic","density_kg_m3":1380},
{"key":"nylon","name":"Nylon 6","group":"Plastic","density_kg_m3":1150},
{"key":"polycarbonate","name":"Polycarbonate","group":"Plastic","density_kg_m3":1200},
{"key":"acetal","name":"Acetal (POM)","group":"Plastic","density_kg_m3":1410},
{"key":"acrylic","name":"Acrylic (PMMA)","group":"Plastic","density_kg_m3":1170},
{"key":"polypropylene","name":"Polypropylene","group":"Plastic","density_kg_m3":916},
{"key":"ptfe","name":"PTFE","group":"Plastic","density_kg_m3":2070},
{"key":"peek","name":"PEEK","group":"Plastic","density_kg_m3":1340},
{"key":"wood","name":"Wood","group":"Other","density_kg_m3":700},
{"key":"glass","name":"Glass","group":"Other","density_kg_m3":2520},
{"key":"aluminium_7075","name":"Aluminium 7075","group":"Metal","density_kg_m3":2810},
{"key":"cast_iron","name":"Cast Iron","group":"Metal","density_kg_m3":7200},
{"key":"pvc","name":"PVC","group":"Plastic","density_kg_m3":1380},
{"key":"concrete","name":"Concrete","group":"Other","density_kg_m3":2400},
{"key":"brass","name":"Brass","group":"Metal","density_kg_m3":8500},
{"key":"bronze","name":"Bronze","group":"Metal","density_kg_m3":8800},
{"key":"gold","name":"Gold","group":"Metal","density_kg_m3":19320},
{"key":"silver","name":"Silver","group":"Metal","density_kg_m3":10490},
{"key":"zinc","name":"Zinc","group":"Metal","density_kg_m3":7140},
{"key":"lead","name":"Lead","group":"Metal","density_kg_m3":11340},
{"key":"magnesium","name":"Magnesium","group":"Metal","density_kg_m3":1740},
{"key":"nickel","name":"Nickel","group":"Metal","density_kg_m3":8900},
{"key":"tungsten","name":"Tungsten","group":"Metal","density_kg_m3":19250},
{"key":"aluminium_anodized_clear","name":"Aluminium, anodized clear","group":"Metal","density_kg_m3":2700},
{"key":"aluminium_anodized_black","name":"Aluminium, anodized black","group":"Metal","density_kg_m3":2700},
{"key":"aluminium_anodized_red","name":"Aluminium, anodized red","group":"Metal","density_kg_m3":2700},
{"key":"aluminium_anodized_blue","name":"Aluminium, anodized blue","group":"Metal","density_kg_m3":2700},
{"key":"aluminium_anodized_gold","name":"Aluminium, anodized gold","group":"Metal","density_kg_m3":2700},
{"key":"aluminium_anodized_green","name":"Aluminium, anodized green","group":"Metal","density_kg_m3":2700},
{"key":"carbon_fibre","name":"Carbon Fibre","group":"Composite","density_kg_m3":1600},
{"key":"fibreglass","name":"Fibreglass","group":"Composite","density_kg_m3":1900},
{"key":"rubber","name":"Rubber","group":"Plastic","density_kg_m3":1100},
{"key":"rubber_soft","name":"Rubber, soft","group":"Plastic","density_kg_m3":930},
{"key":"silicone","name":"Silicone Rubber","group":"Plastic","density_kg_m3":1150},
{"key":"polystyrene","name":"Polystyrene","group":"Plastic","density_kg_m3":1050},
{"key":"polystyrene_foam","name":"Polystyrene Foam","group":"Plastic","density_kg_m3":30},
{"key":"hdpe","name":"Polyethylene (HDPE)","group":"Plastic","density_kg_m3":950},
{"key":"oak","name":"Oak","group":"Wood","density_kg_m3":750},
{"key":"pine","name":"Pine","group":"Wood","density_kg_m3":500},
{"key":"mahogany","name":"Mahogany","group":"Wood","density_kg_m3":600},
{"key":"walnut","name":"Walnut","group":"Wood","density_kg_m3":650},
{"key":"leather","name":"Leather","group":"Other","density_kg_m3":860}],
"appearances":[
{"key":"steel_satin","name":"Steel, satin","group":"Metal","color":[0.62,0.63,0.65]},
{"key":"steel_polished","name":"Steel, polished","group":"Metal","color":[0.76,0.77,0.79]},
{"key":"steel_brushed","name":"Steel, brushed","group":"Metal","color":[0.64,0.65,0.67]},
{"key":"steel_blued","name":"Steel, blued","group":"Metal","color":[0.17,0.2,0.27]},
{"key":"steel_black_oxide","name":"Steel, black oxide","group":"Metal","color":[0.11,0.11,0.12]},
{"key":"steel_galvanized","name":"Steel, galvanized","group":"Metal","color":[0.66,0.68,0.7]},
{"key":"steel_rusty","name":"Steel, rusty","group":"Metal","color":[0.48,0.27,0.16]},
{"key":"stainless","name":"Stainless steel, brushed","group":"Metal","color":[0.7,0.71,0.72]},
{"key":"stainless_brushed_long","name":"Stainless steel, brushed long","group":"Metal","color":[0.71,0.72,0.73]},
{"key":"stainless_satin","name":"Stainless steel, satin","group":"Metal","color":[0.72,0.73,0.74]},
{"key":"stainless_polished","name":"Stainless steel, polished","group":"Metal","color":[0.8,0.81,0.82]},
{"key":"stainless_mesh_large","name":"Stainless steel mesh, square large","group":"Metal","color":[0.72,0.73,0.74]},
{"key":"stainless_mesh_small","name":"Stainless steel mesh, square small","group":"Metal","color":[0.72,0.73,0.74]},
{"key":"aluminium_satin","name":"Aluminium, satin","group":"Metal","color":[0.8,0.81,0.83]},
{"key":"aluminium_polished","name":"Aluminium, polished","group":"Metal","color":[0.86,0.87,0.88]},
{"key":"aluminium_brushed","name":"Aluminium, brushed","group":"Metal","color":[0.79,0.8,0.82]},
... (184 more lines)
```

## More argument examples

- the material and appearance libraries:
  `{}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
