# Parity report: the ANIMATION workspace in depth (animation-depth)

Branch `parity/configurations`. The question: what does Fusion's Animation workspace offer, option
by option, that ours has not, or has thinner? What was already there is in
`docs/fission180/parity/animation.md`.

## Next

(kept current while the work goes on)

1. Everything in the list below marked "to build", from the top.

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

| # | Option | Fusion | Ours before | Plan |
|---|---|---|---|---|
| 1 | Storyboards per configuration | each configuration its own | one set shared by all: a move made for the short one played on the long one too | to build |
| 2 | Duration in Edit Action | Start, End, Duration, each follows the others | the length was only shown | to build |
| 3 | Storyboard Copy and Paste | on the tab's menu | Duplicate only, never into another configuration | to build |
| 4 | Copy / paste of actions | not offered (much asked for) | nothing | to build: the parent's list names it |
| 5 | Reverse of single actions | whole storyboards only | whole storyboards only | to build: the parent's list names it |
| 6 | Editing what a move does | not confirmed | delete it and do it again | to build |
| 7 | Moving a callout to another point | not confirmed | delete it and do it again | to build |
| 8 | Timeline zoom | not confirmed | the ruler always fits everything | later |
| 9 | Explode with hidden or suppressed parts | not confirmed | to be checked | check |
| 10 | Joints, nested parts, inserted designs, Undo | joints ignored, the rest works | to be checked | check |

