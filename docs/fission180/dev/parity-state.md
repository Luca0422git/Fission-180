# The parity round of 2026-12-22: who does what, and how to go on

Asked by Luca on 2026-12-22 (07:00 UTC): keep working on the release of 0.1.0-beta.4.5.3; make Claude use
Fission through the AI connector as effectively and efficiently as possible; draw meshes of millions of
triangles fast; test the other areas of the Design workspace (plastic, sheet metal, ...); build what is
missing for parity with Fusion. "I want my usage to be maxed out when I wake up. If it maxes out, make
sure the tasks are able to resume when I reset my usage."

Release first: nothing goes to `develop` before `fission180-v0.1.0-beta.4.5.3` is out (from deb9993daa, full
run 50991016546; started by the script `release_when_green.sh` in the parent's scratchpad).

## Local helpers (the parent's machine)
Rules: `parity-rules-local.md`. Their work is in the newest save point of this branch: the commit message
lists branch, tree and commit; `git branch <name> <commit>` brings one back.

| Branch | Task |
|---|---|
| next/ai-slim | AI connector: tool list, instructions and replies at least halved, core set for apps that cannot load tools on demand |
| next/ai-use | AI connector: six real parts built through it, the costly general causes fixed, before / after table |
| next/mesh-speed | drawing, hovering and selecting meshes of 100k to 8M triangles |
| next/sheet-metal | testing and fixing the SHEET METAL tab, eight areas |
| next/plastic-surface | testing and fixing PLASTIC and SURFACE, eight areas |
| next/parity-browser | Cut, Redefine Sketch Plane, select commands, Save Copy As, Edit In Place, View menu, ViewCube front, marking menus |
| next/parity-sim | global loads, point masses, connectors, Simplify, results wireframe, Arrange Dimensions, thread milling |

## Cloud helpers (sessions of the parent; brief: `parity-brief.md`)
parity/configurations, sketch, sketch-3d, joints, components, timeline, drawings, loft-surface, modify,
mesh-tools, display, files, ai-sheet-plastic, ai-assembly, ai-solid, test-solid, test-panels. Each keeps its
"Next" list in `docs/fission180/dev/hunt-reports/AREA.md` on its own branch.

## After that
1. Release out: merge the finished branches into `develop` one at a time (order: small and shared first, AI
   catalogue before the AI tools), make the generated files again (`make_ai_docs.py`, `parity.py`), update
   `remaining-gaps.md`, CHANGELOG, MEMORY.md; full run green; then the next release when Luca says so.
2. Left out on purpose, Luca's to decide: the FORM workspace (T-splines), rendering.

## State at 08:25 UTC, 2026-12-22
Local branch `next/merge` holds the finished first lists of: parity/ai-solid, ai-sheet-plastic, test-panels,
configurations, drawings, display, next/parity-browser, next/ai-slim, next/parity-sim. next/ai-use merges
itself onto `next/integration` (an earlier state of the same). parity/joints comes through next/parity-browser.
Every helper that finished got a second list by message; it stands in its report's "Next".

## The release 0.1.0-beta.4.5.3 (written 09:10 UTC, 2026-12-22)

- Release run 51005381486 on develop deb9993daa: its Linux job was cut off at the 60-minute limit (everything
  passed so far). Repeated since 09:00:13; may be cut off again at 10:00.
- Plan B: commit 5f0be3f95a4b8442bd1cfe51115785a6354f5309 (deb9993daa + 150 minutes for that job) is tested in run
  51016907016 (this session's own branch). When the repeat is cut off and that run is green:
  `git push origin 5f0be3f95a4b8442bd1cfe51115785a6354f5309:refs/heads/develop`, then dispatch the patch release
  (ref=develop, inputs[publish]=true). The script release_plan_b.sh does it by itself while this container lives.
- When the repeat releases it: the commit goes to develop with the next batch.

## Merging (09:16 UTC)

- `next/merge` (its commit is in the newest save point's message) holds 17 branches: ai-solid (2 lists), ai-sheet-plastic
  (list 1), test-panels, configurations (2), parity-browser (1), ai-slim (1), parity-sim (1), drawings, display, components,
  sheet-metal (1), ai-use (1), loft-surface, timeline, mesh-tools, files, sketch-3d.
- The helper itself merges next/merge into its branch first and reports the commit: ai-sheet-plastic (list 2),
  plastic-surface (list 1); joints comes through next/parity-browser (one Lock).
- Lists still open: sketch, modify, ai-assembly, test-solid (list 1); test-panels, drawings, display (list 2); and everyone
  above on the next list (the messages sent are in each branch's report under "Next").
