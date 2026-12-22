# Parity report: the ANIMATION workspace in depth (animation-depth)

Branch `parity/configurations`. The question: what does Fusion's Animation workspace offer, option
by option, that ours has not, or has thinner? What was already there is in
`docs/fission180/parity/animation.md`.

## Next

Nothing is open. Closed on 2026-12-23: a move's trail line can be pulled longer (Edit Start/End: its blue arrow, or
Longer Trail Line), never shorter, as in Fusion (Autodesk forum, "Trail lines: misaligned, incorrect position after
update, resizing"). In Fusion the line itself is clicked; here its action is opened. Checks: scenario
`animation_copy_paste` C, `reports_closed_check` `trail_pulled`.

## How Fusion does it (looked up 2026-12-22)

Autodesk's help pages cannot be opened from here, so this is what search excerpts of them say.

| What | Source |
|---|---|
| **Each configuration has storyboards of its own**, starting with one empty one; more can be added to the same configuration. Activate a configuration in the browser, then animate it. An exploded view is made from each. | Help, "Animate configurations" (CFG-ANIMATE); "Configuration workflows" |
| Right-click an action to change its **start, end or duration**; a change of the duration adds or takes time at the end. | Same page; help, "Activity 3: Edit an animation" |
| A storyboard is copied from its tab's right-click menu and pasted back, then reversed: explode, then assemble. | Autodesk blog, "Animation Deep-dive" |
| **Single actions cannot be copied** (an Autodesk tester: an action depends on where it was made, a copy could surprise). People have asked for it for years. | Forum, "Copy-Paste Animation Actions"; idea board, "Copying transform component animations" |
| Callouts: red pin in space, turning green over a component; the text of one that exists can be edited; dragged along the timeline. | Help, "Create callouts", "Activity 5" |
| Joints are not followed: every part is moved on its own. | Autodesk support, "How to animate joints in Fusion" |
| Auto Explode: One Level leaves subassemblies whole, All Levels goes down to the last part; scale, one step or in sequence, trail lines. | Help, "Explode one level", "ANI TRANSFORM" |
| Publish: this storyboard or all; window size, presets, or custom with a locked shape. | Help, "Publish documents" |
| Named views cannot be made in the workspace. | Idea board, "Named views in animation" |

## What was missing or thinner

H = `headless/animation_depth.py` (real FreeCAD, places worked out by hand), G = a GUI scenario with
real clicks and keys, U = `unit/test_animation_core.py`.

| # | Option | Fusion | Ours before | Now | Check |
|---|---|---|---|---|---|
| 1 | Storyboards per configuration | each its own | one set for all: a move made for the short one played on the long one | built; the browser of the workspace lists the configurations, double-click activates one | H A, U, G `animation_copy_paste` D |
| 2 | Exploded view of a configuration on a drawing | made from its storyboard | changed with the active configuration | built: stays as drawn until its configuration is active again; named "Storyboard1 (Long)" meanwhile | H B |
| 3 | Duration | Start, End, Duration follow each other | shown, not typed | built | G `animation_copy_paste` C |
| 4 | Storyboard Copy, Paste | on the tab | Duplicate only | built, also into another configuration | G `animation_copy_paste` D, H C |
| 5 | Copy and paste of actions | not offered, much asked for | nothing | built: Ctrl+C, Ctrl+V at the playhead, Ctrl+A; onto another component from the name of its row | U, H C, G A and B |
| 6 | Reverse of single actions | whole storyboards only | whole storyboards only | built as Paste Reversed: explode, copy, paste reversed later, and it goes together again | U, H C, G A |
| 7 | How far a move goes, changed later | not confirmed | delete it and start again | built: X, Y, Z Distance and Angle in Edit Start/End | H C, G C |
| 8 | A callout moved to another point | not confirmed | delete it and start again | built: click the new point while Edit Start/End is open | G `animation_zoom_callout` B |
| 9 | Timeline zoom | not confirmed | the ruler always fitted everything | built: Ctrl+wheel, Shift+wheel, a scroll bar | U, G `animation_zoom_callout` A |
| 10 | Stretch several bars | not confirmed | only the one dragged | built: with several selected, dragging the end of one makes all longer or shorter | U, G `animation_copy_paste` C |
| 11 | AI | - | times and Delete only | `anim_action`: duration, move, angle, text, copy_to, reversed, onto; `anim_storyboard`: copy, paste | H C |
| 12 | The parts of an inserted design | animated one by one | the design moved as one piece | built on the component tree of `parity/components`: animate, explode, hide its own parts; they keep their animation after Get Latest, Switch Configuration and Break Link | H `inserted`, `the_same_part`; `configurations_check` |

Already as deep as Fusion, looked at again and left alone: New Storyboard (Clean, From end of
previous), Rename, Duplicate, Reverse, Delete, order of the tabs; the scratch zone; moving and
stretching bars, several at once; Transform Components with Set Pivot; Restore Home; Auto Explode one
level and all levels, Manual Explode, scale, one step or in sequence, trail lines (each can be
hidden); Show/Hide with a fade; View on and off; Publish Video (this storyboard or all, the sizes).

## Fixed

- **A drag in the 3D view moved the real design.** In Animation, pressing on a part and dragging was
  the Design workspace's Component Drag: the part moved in the design itself, and Undo in Animation
  does not take a design step back. Older than this branch. It now does nothing of the kind in
  Animation, Simulation and Manufacture (`joints_drag._in_design`; G `animation_zoom_callout` C, both
  checks failed before).
- **Auto Explode reckoned with parts nobody sees.** With a big hidden crate around the parts, the lid
  flew 500 mm sideways instead of a gap up. Hidden parts are left out now, unless the storyboard shows
  them later or they are picked (H D, failed before).
- **A new part got a deleted part's animation.** FreeCAD gives the internal name of a deleted part to
  the next one. Storyboards now remember which part they mean (H, failed before).
- **Ctrl+Z in Simulation, Manufacture or on a drawing took back steps of the design**, out of
  sight. It now takes back only what was done in that workspace (G `workspaces_look_only`).
- **Keys that changed the design from a workspace that only looks at it**: M, Q, E, H, J and A on a
  drawing sheet opened design commands, and a key a person had assigned was not held back anywhere. Each
  was tried for real in Animation, Simulation, Manufacture, View and Drawing: dragging parts, Move's
  keys, Delete, joint limits, snapping, the marking menus and the browser's menus (G
  `workspaces_look_only`, 134 checks). The marking menus, browser menus, Delete and double-click were
  already clean.
- **Edit Start/End rounded the times to hundredths** even when only a callout's text was changed (a
  Sequential Explosion has thirds of seconds). G `animation_zoom_callout` B looks at a callout that starts at a third of a second.

## Choices, and what to look at

- The storyboards a design had before it got configurations belong to its original configuration. A new
  configuration starts with one empty storyboard, as Fusion's help says. Deleting a configuration
  deletes its storyboards, in the same Undo step.
- A pasted move keeps its direction in the design; a pasted turn goes about the same spot of the part,
  wherever the part is by then (so a copied "roll" rolls on). Autodesk's own reason for not offering
  this is that such copies can surprise.
- Joints are not followed, as in Fusion: each part moves on its own.
- What was copied is kept until Fission 180 closes, and only for the same design.
- Wheel gestures and "Paste Reversed" are my own wording and choice: nothing was found about Fusion's.

## Tests run

- `animation depth done 55`, `configurations check done 206`, component parity 81, assembly hunt 74: none BAD. `test_animation_core`: 87 tests OK.
- All 21 scenarios with "anim" in their name (book_animation_*, sweep_animation, replay_animation,
  ai_workspace_animation, animation_publish_close, book_drawings_animation and the two new ones):
  PASS. After the last change (stretching several bars) four of them again: animation_copy_paste,
  book_animation_timeline_select, _timeline_edits, _storyboards.
- Around the drag fix: joints2_drag, joints2_slider, selection_filters, book_joints_limits,
  book_joints_ground, replay_14_strandbeest, fixdecal_components, navigation_stuck_buttons: PASS.
- book_drawings_exploded, configurations_table, configurations_assembly, vr_menus: PASS.
- Before that last change: `--only golden`: 720 pass, 2 xfail; `--only headless`: all passed (1114 calls, 0 failed, 0 missing).
- Unit suite without FreeCAD: only the generated files' tests are red (`test_ai_docs_contract`,
  `test_parity`); with `parity.py` and then `make_ai_docs.py` run they pass (in that order: the AI
  documents hold a copy of the checklist). They were put back, as the brief says.
- Unit tests with FreeCAD: those of animation, configurations, drawings, inserts, joints, parameters,
  sheet metal, plastic and timeline (57 tests OK). Not run on the last code: the others (fillets,
  threads, meshes...), the stress runs, the whole scenario list, Windows, a real headset.

## Change list

- New: each configuration of a design has its own animations.
- New: copy and paste of actions in the animation timeline (Ctrl+C, Ctrl+V), also backwards and onto
  another part; copy and paste of whole storyboards, also into another configuration.
- New: an action's duration, distance and angle can be typed after it was made; a callout can be moved.
- New: with several bars selected, dragging the end of one stretches them all.
- New: the animation timeline zooms (Ctrl + mouse wheel).
- New: Claude and other AI apps can do all of that too.
- Fixed: dragging a part in the Animation, Simulation or Manufacture workspace no longer moves it in the
  design.
- Fixed: Auto Explode no longer reckons with hidden parts.
- New: the parts of an inserted design can be animated, exploded and hidden one by one, and keep their
  animation when the design is updated or its configuration is switched.
- Fixed: Undo and shortcut keys in Simulation, Manufacture and drawings no longer change the
  design behind your back.
- Fixed: a new part no longer takes over the animation of a deleted one.
