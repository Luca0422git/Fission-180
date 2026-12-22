# Components, parity round of 2026-12-22 (branch `parity/components`)

## Next

The first list is done and merged by the parent (in `next/integration`). Second list, 2026-12-22 08:35:

1. [x] a. joints between the parts inside a pasted component come along
   [x] b. a mirrored copy pasted into another design, as a real mirrored component there
   [x] c. designs inserted with a link before get their component tree on Get Latest, keeping joints and places
2. [x] A stranger's test of assemblies, own report `assembly-workflows.md`: gripper (12 linked files), desk
   lamp (top-down), drawer unit (patterns, hardware), machine frame (60 parts, nested)
3. [x] Speed at 60, 200, 500 components: activate, move, open, save (not the drawing of the view)

4. [x] Two old commits of `fix/ki-component-timeline` (ad94a00d7c, 6f8afa1ada), against today's code. There already:
   joints on parts inside pasted copies, a mirrored component edited on its own, an old file's joint that moves the
   whole copy (it had no check; it has one now, with the old file). Missing, now built: deleting a component takes
   the steps it made on other components' bodies (`components._owned_steps_go`); a copy that takes over gets them.

**For the merge: run `tools/fission180/make_ai_docs.py`** (generated files are not committed here). Edit In Place,
Cut, Lock and Save Copy As are another helper's: only reported.

## Built

- **Paste between two open designs (G-16).** Ctrl+C on a component in one design, Ctrl+V or Paste New
  in another (keys, the browser's menus, Command Search): it comes in with everything in it, its steps and
  the parameters they use, then Move opens. One undo step; Esc takes it away. A body can be pasted too.
  Code: `design_paste.py`, `clipboard_ui.py`. Checks: `headless/component_parity_check.py` (paste, clash),
  scenario `components_between_designs` (A, B, E).
- **An inserted design keeps its component tree (G-22).** Insert into Current Design shows the design's own
  components inside the inserted one, nested, named and placed as there. Get Latest and Break Link
  keep the tree. Code: `design_insert.py`. Check: `component_parity_check.py` (linked).
- **Scale of components (G-50).** MODIFY > Scale, click a component's row: everything in it grows about one
  point, spacing included, in one step. Uniform only. Code: `scale.py`, `scale_ui.py`,
  `modify_bodies.ScaleCopyFollower`. Checks: `component_parity_check.py` (scale), scenario
  `components_between_designs` (C, D).
- **Body names survive a STEP round trip (G-10).** Code: `step_names.py`, `exchange.py`, `step_import.py`.
  Checks: `unit/test_step_names.py`, `component_parity_check.py` (step), scenario `export_report` (C).
- **AI tools:** `copy_component` has `from_design`; `scale` has `component`. Check:
  `component_parity_check.py` (ai).

- **Second list: joints come along (1a).** Paste New, a paste into another design, a design dragged in and Break
  Link bring the joints between the copied parts (type, name, limits, offsets, formulas), Rigid Groups, Motion
  Links and Contact Sets. Code: `joints_carry.py`. Check: `component_parity_check.py` (joints).
- **A mirrored copy goes to another design (1b)** as a component of its own: the original's features and a last
  Mirror step in each body, so a dimension can still be changed. When the mirrored copy has steps of its own, it
  comes in with those on the solid as it is. Code: `mirrored_part.py`, `design_paste.py`. Checks:
  `component_parity_check.py` (mirrored), scenario `assembly_from_files` (D).
- **Designs inserted before this round grow their component tree on Get Latest (1c)**, keeping joints, places and
  copied faces. Code: `design_insert._grow_tree`. Check: `component_parity_check.py` (flat).

## Fixed

- Break Link, and a design dragged from the Data Panel, left a second, hidden set of parameters
  ("Parameters001") that Change Parameters never showed.
- A Scale over bodies of several components: a component moved afterwards jumped at the next recompute
  (its scale point was read from where the parts stand now).
- An original and its linked copy scaled together: the copy was scaled twice.
- Paste New of a component with components in it: an inner component's timeline step stood after its own
  features.
- STEP written without the window (AI command line): the design's own bodies went out as a part
  "Name001" and came back inside an extra component.

## Closed already

- **G-13 Mirror of components**: `component_pattern.py` (kind mirror), `instances.is_mirrored`; scenarios
  `book_modifyc_mirror_assembly`, `component_mirror_edit`.
- **G-14 a copy keeps its nested components**: `instances.NESTED_OF`; scenarios `book_components_nested`,
  `book_components2_structure`.
- **G-15 deleting the original**: `handover.py`, `instances.hand_over`; scenario `components_handover`,
  `headless/handover_check.py`.

## Decisions (nobody to ask)

- Ctrl+V into another design makes an independent copy, like Paste New, and says so. Autodesk's help
  describes only Paste New for this; its blog says the timeline comes along.
- Pasting a body into another design works here with its steps; Fusion blocks it while history is on.
- A parameter name taken with another value: the copy's becomes `Width_1`. Not confirmed for Fusion.
- Scale takes components in a design with history. Fusion does so only without history.

Autodesk's pages could not be opened from here: search excerpts only (sources in `parity/components.md`
Part 6 and `parity/shell-draft-scale.md` S2b).

## What is left, and why

- A mirrored part has no joints when pasted: a Mirror has none either, as in Fusion (joints are not mirrored).
- A scaled component's own origin stays where it is: Scale changes its bodies (Fusion's works on bodies too).
- Whether Fusion itself keeps body names over STEP: its forum contradicts itself.

Closed in the closing round (2026-12-22): **a single part out of a mirrored sub-assembly** can be pasted, with its
steps, where it stands (`check_part_of_mirrored`). `remaining-gaps.md` no longer lists these gaps.

## Tests run

The second list, on the code with `develop` of 2026-12-22 merged in: see `assembly-workflows.md`, "Tests run".
The first list:

`origin/develop` had nothing newer to merge. On the final code (6859e10fee):

```
golden summary: {'pass': 720, 'xfail': 2}          (the 2 expected failures are older)
Ran 7044 tests in 1900.508s  FAILED (failures=2, skipped=24)
  test_every_generated_file_is_current, test_generator_script_agrees: generated docs/ai out of date.
  With make_ai_docs.py run (not committed): test_ai_docs_contract.py 29 passed
components_between_designs: PASS (236 checks)      exchange2_export: PASS (89 checks)
exchange2_link: PASS (42 checks)                   exchange2_step_insert: PASS (76 checks)
exchange2_step_open: PASS (80 checks)              export_formats: PASS (54 checks)
export_report: PASS (62 checks)                    import_report: PASS (39 checks)
insert_step: PASS (38 checks)                      vex_insert_many: PASS (37 checks)
headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing
docs summary: 259 items, 0 failed, 1971 calls
agent summary: 81 checks, 0 failed
rebuild summary: 6 parts, 178 checks, 0 failed
rebuild-mcp summary: 15 checks, 0 failed
recognize summary: 71 parts, 0 failed
== all passed

[exited with code 0]
```

One commit earlier (only the STEP naming without the window changed since), 30 scenarios of the area, all
passed, among them components2_copy, _move, _pattern, _marker, components_handover, component_mirror_edit,
exchange_get_latest, versions_link, data_panel_fusion, files_partly_read, sketch_on_linked_copy,
shell_draft_scale, shell_draft_qa_scale, modify2_scale, drawing_assembly, joints_components.
`headless/assembly_hunt_check.py`: 74 checks, none bad (its Break Link and Get Latest cases now look inside
the tree). `component_parity_check.py`: 43 checks; on the old code it fails in every group.

## Change list

- Copy a component in one open design and paste it into another, with its features and parameters.
- An inserted design shows its own components in the browser, instead of one flat list of bodies.
- Scale takes a whole component: everything in it grows together.
- Bodies keep their names when a design goes out and comes back as STEP.
- Break Link no longer leaves a hidden second set of parameters.
- Claude can copy a component from another open design and scale a component.
