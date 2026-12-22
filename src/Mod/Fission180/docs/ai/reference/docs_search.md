# `docs_search`: Search the documentation

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: (Fusion's help search, for Fission 180). Category: Help. Read-only. Needs nothing.

## What it does

Search Fission 180's documentation for AI models: the handbook (how Fission 180 works, Fusion's ideas mapped to Fission 180, coordinates, the timeline, undo, checking your work, failures and how to recover), the selector cookbook, tested recipes for common parts, one reference page per tool (every argument, errors, a real example) and Fission 180's own user documentation (cheat sheet, known issues, one Fusion parity spec per feature). Answers the best sections, ranked by how well their words match (BM25), each with a snippet and its address (a path with #anchor) to give to docs_read. Search before guessing how a tool or feature behaves. scope: all, or recipes, reference, user, examples, or one document path.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `query` (required) | string |  |  |  | words to look for, e.g. 'shell remove top face thickness' |
| `limit` | integer |  | `8` | >= 1, <= 30 | how many sections to answer |
| `scope` | string |  | `"all"` |  | all (default), a folder (recipes, reference, user, examples) or a document path such as handbook.md |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Called without arguments, the arguments are refused before anything runs: `Not done: query is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: find how to hollow a part

Starting from Fission 180 with no design open.

The call:

```json
{"tool": "docs_search", "args": {"query": "shell open top wall thickness", "limit": 3}}
```

The answer:

```text
3 of 1235 matching sections (read one with docs_read and its path):
examples/golden-models.md#shell-22  Golden models by feature: shell (22)
  ... outside [fission180-shell, hollow] - `sf_shell_open_box`: Box 40x30x10, Shell: top face taken away, 2 mm inside [fission180-shell] - `sf_shell_outside_rounded`: Box, Shell Outside 1 mm (top taken away), Shell Type Rounded [fission180-shell] ...
user/parity/shell-draft-scale.md#shell-modify--shell  Parity spec: Shell, Draft and Scale (outline 7.6): Shell (MODIFY > Shell)
  ... (Inside to Both, faces to body): the later steps keep their faces (`follow.py`, golden `sf_shell_swap_presspull_follows`, `sf_shell_both_edit_presspull`) | | Change Parameters lists the shell's thicknesses | Same (also for Fission 180's ...
reference/shell.md#example-1-hollow-the-plate-open-at-the-top-2-mm-walls  `shell`: Shell: Example 1: hollow the plate, open at the top, 2 mm walls
  Starting from this design (made by these calls): The call: The answer:
```

## More argument examples

- how to pick the edges to fillet:
  `{"query": "fillet edges after a hole"}`
- the recipes about boxes with a lid:
  `{"query": "enclosure lid", "scope": "recipes", "limit": 3}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
