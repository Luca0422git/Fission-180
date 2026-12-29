# `import_partdown`: Import Partdown

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: File > Open, and INSERT > Insert STEP (a Partdown design). Category: Import and export. Changes the design (one undo step). Its undo step is named like "AI: Import Partdown". Needs nothing.

## What it does

Bring a Partdown design into Fission 180 with its whole timeline: a component for each part, its sketches and features as steps, its parameters as user parameters, copies, mirror images and joints. Partdown is a text format for parametric CAD: files *.part.txt (a part) and *.asm.txt (an assembly) whose first line is "partdown 2" or "partdown 3", often in the folder project/ of a CAD artifact. How: read EVERY *.part.txt and *.asm.txt of the project (and each .svg or .dxf that a line imports), and send each one whole and unchanged in files, under its own name. Leave out *.mesh.txt. When it is too much for one call: send some files with more: true, and the rest with the batch the answer names; the last call leaves more out. A long file can be cut too: its next piece, under the same name, goes on where the last one stopped. Do not rewrite, shorten or repair a text: a line that Fission 180 cannot convert is answered with its file, its line and the reason; that part stops before the line and is marked unfinished, the other parts come in whole. Tell the person about these lines. insert brings it into the open design as one component; without it a new design is made. main: only when an answer asks which file is the design. dry_run only says what would come in and what cannot be converted; its batch then builds the design without sending the texts again. expected (the content or the path of the project's expected.json) and step_path (its STEP file) compare every part that was built with the numbers and the solids of the original; a part that cannot be built then gets its finished shape from the STEP file, marked as having no timeline. A STEP file that a line of the design imports or uses part by part comes along by itself with a folder or zip; with texts give its path as step_path. update: the text of a design that was imported changed: send the files that changed, with update: "design" (or the id of its component, when the open design has several), and only that is changed in the open design. What the person did in it since (dimensions, own steps, joint ranges) stays. Use dry_run first: it lists what will change, what stays, and what the person AND the file both changed, with both values: ask the person about those, then call again with the batch and choices: {the id of a change: "file" or "mine", the person's}. Without a choice the person's value stays. A large design takes minutes. One Undo takes all of it back; a stopped or failed call leaves nothing behind.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `files` | object |  |  |  | {name: whole text} of every file; with update: of the changed ones |
| `path` | string |  |  |  | instead: a folder, .zip or file on this computer |
| `more` | boolean |  | `false` |  | the rest follows in a next call |
| `batch` | string |  |  |  | the id of files sent before |
| `main` | string |  |  |  | the design's own file, when asked |
| `dry_run` | boolean |  | `false` |  | only say what would come in, or change |
| `insert` | boolean |  | `false` |  | into the open design, not a new one |
| `expected` | string or object |  |  |  | expected.json (content or path): compares the parts |
| `step_path` | string |  |  |  | its STEP file, compared too; or the one that a line imports |
| `update` | string |  |  |  | "design", or the id of the component to bring up to date |
| `choices` | object |  |  |  | with update: {id of a change: "file" or "mine"} |

## Answer

A plain sentence, then JSON with: `design`, `parts`, `parameters`, `cannot_be_converted`. The example below shows a real one.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: give files (the texts by name) or path (a folder, .zip or file).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a design written as text: two parts, a joint and two parameters, as a new design

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "import_partdown", "args": {"files": {"stand.asm.txt": "partdown 2\nassembly \"Tray with a pin\" {\n  use tray = part(\"tray.part\")\n  use pin = part(\"pin.part\")\n  joint turn = revolute(tray.hole, pin.foot, same_way: true)\n}\n", "tray.part.txt": "partdown 2\npart \"Tray\" {\n  param hole_d: length = 5.2 in 4..8 \"For the pin\"\n  sketch outline on xy { plate = rect(40, 20) - circle(d: hole_d) }\n  body = extrude(outline, 4)\n  frame hole = place(z: [0, 0, 1], origin: [0, 0, 4])\n}\n", "pin.part.txt": "partdown 2\npart \"Pin\" {\n  param tall: length = 24\n  sketch round on xy { edge = circle(d: 5) }\n  body = extrude(round, tall)\n  frame foot = place(z: [0, 0, 1], origin: [0, 0, 0])\n}\n"}}}
```

The answer:

```text
Tray with a pin: 2 parts, 2 components in place, 1 joint, 2 parameters, in the design 'Tray with a pin' (id 'Tray_with_a_pin'). Every part was built to its end. Bodies now: Body1 of Tray: 3115.05 mm3, 40 x 20 x 4 mm from (-20, -10, 0); Body1 of Pin: 471.239 mm3, 5 x 5 x 24 mm from (-2.5, -2.5, 4).
```

## Example 2: what would come in, before anything is built

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}}
]
```

The call:

```json
{"tool": "import_partdown", "args": {"files": {"stand.asm.txt": "partdown 2\nassembly \"Tray with a pin\" {\n  use tray = part(\"tray.part\")\n  use pin = part(\"pin.part\")\n  joint turn = revolute(tray.hole, pin.foot, same_way: true)\n}\n", "tray.part.txt": "partdown 2\npart \"Tray\" {\n  param hole_d: length = 5.2 in 4..8 \"For the pin\"\n  sketch outline on xy { plate = rect(40, 20) - circle(d: hole_d) }\n  body = extrude(outline, 4)\n  frame hole = place(z: [0, 0, 1], origin: [0, 0, 4])\n}\n", "pin.part.txt": "partdown 2\npart \"Pin\" {\n  param tall: length = 24\n  sketch round on xy { edge = circle(d: 5) }\n  body = extrude(round, tall)\n  frame foot = place(z: [0, 0, 1], origin: [0, 0, 0])\n}\n"}, "dry_run": true}}
```

The answer:

```text
Nothing was built. Tray with a pin: 2 parts, 1 joint, 2 parameters, 6 steps. import_partdown with batch 'b2' and no files builds it.
{"design":{"title":"Tray with a pin","main":"stand.asm","parts":2,"shaping_parts":0,"standing":2,"joints":1,"parameters":2,"steps":6},
"parts":["Tray","Pin"],
"parameters":["hole_d","tall"],
"cannot_be_converted":[]}
```

## More argument examples

- a design sent as text:
  `{"files": {"pin.part.txt": "partdown 2\npart \"Pin\" {\n  param length: length = 24\n  sketch round on xy { edge = circle(d: 5) }\n  body = extrude(round, length)\n}\n"}}`
- what would come in, and what would not:
  `{"files": {"pin.part.txt": "partdown 2\npart \"Pin\" {\n  param length: length = 24\n  sketch round on xy { edge = circle(d: 5) }\n  body = extrude(round, length)\n}\n"}, "dry_run": true}`
- a design on this computer into the open one:
  `{"path": "/home/me/designs/stand.zip", "insert": true}`
- what a changed file would do to the design that was imported:
  `{"files": {"pin.part.txt": "partdown 2\npart \"Pin\" {\n  param length: length = 30\n  sketch round on xy { edge = circle(d: 5) }\n  body = extrude(round, length)\n}\n"}, "update": "design", "dry_run": true}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
