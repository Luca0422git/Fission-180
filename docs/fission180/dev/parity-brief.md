# The parity round of 2026-12-22: the brief every helper follows

Fission 180 is a FreeCAD 1.1.4 fork that aims at Autodesk Fusion parity. Its owner, Luca, is a
beginner: write everything he will read in plain words. What he asked for: make sure "Claude is able to
use fission as effectively and efficiently as possible", test the other areas of the Design workspace, and
"go through the fission tool and start working on the features that we are missing for parity with Fusion".
He wants the night used fully, and every task able to go on after a usage limit.

You are one of about two dozen helpers, each on one area. Your first message names AREA, BRANCH and your
list. The parent session merges the branches, runs everything together and releases. Nobody can answer
questions tonight: decide yourself, the way Fusion does it, and write the decision in your report.

## Your branch, and being able to go on later

- Read `CLAUDE.md`, the newest entries of `MEMORY.md` that name your area (grep it, it is long),
  `docs/fission180/feature-outline.md` sections 0-5 and `docs/fission180/dev/lessons.md`. Follow them,
  except where this page says otherwise.
- Work only on BRANCH. If `origin/BRANCH` exists, you or an earlier helper began: check it out, read
  `docs/fission180/dev/hunt-reports/AREA.md`, merge `origin/develop`, carry on from its "Next" list.
  If not, make it from `origin/develop`.
- NEVER push to `develop` or `Release` (a release is going out from `develop`: one push there breaks
  it), never open a pull request, start a workflow, a build or a release.
- **Every commit message has `[skip ci]` on a line of its own**, else each push starts a 75 minute test
  run and two dozen helpers block the release for hours.
- The work can stop at any moment (usage limit). So: commit and push at least every 30 minutes, also
  unfinished work ("WIP"), and before each long step update `hunt-reports/AREA.md`: a "Next" list on
  top (what is done, what is half done and where, what comes next). Told to continue, start from it.
- Do not touch `CHANGELOG.md`, `MEMORY.md`, `VERSION`, `_FALLBACK_VERSION`, `lessons.md`, and do not
  commit generated files (`src/Mod/Fission180/docs/ai/`, `docs/fission180/parity-checklist.md`): what
  belongs there goes in your report.

## What you may change

- `src/Mod/Fission180/`, `tools/fission180/`, `docs/`. Not FreeCAD's C++, not `tools/fission180/android/`: a
  patch release carries only the Python module. What needs more: "needs a full build" in the report.
- Log lines start with `[Fission 180]`. No exception leaves a command, a timer or an event handler.
- Copy Fusion's behaviour, never its assets, wording or code. Not sure how Fusion does it: look it up
  on the web (Autodesk's help and forum), and name the source; say so when you could not confirm it.
- Other helpers change other files at the same time: small changes to the point, no reformatting, no
  renames. Areas taken by others: AI catalogue and instructions; AI tools in general; drawing of big
  meshes; sheet metal; plastic and surface testing; browser, file and select commands; simulation loads,
  thread milling and Arrange Dimensions. Leave those lists alone unless your message gives you a part.

## A feature is done when

1. **It was really missing.** The gap lists (`docs/fission180/dev/remaining-gaps.md`,
   `docs/fission180/parity-checklist.md`) are older than the code: look for it first. Is it there, say so
   in the report ("closed already", with the place) and go to the next.
2. It works from its ribbon or menu place, Command Search and the right-click menu Fusion has it in, with a
   tooltip and dialog like its neighbours; live preview where Fusion has one.
3. Undo is one step; Cancel leaves nothing; editing it later opens the same dialog with its values; it
   survives save, close and open; steps after it keep their faces when it changes; it works in a
   component, on several bodies, with parameters in its boxes; impossible values get a plain reason.
4. It has tests with numbers worked out by hand, which fail without it, and the tests around it pass.
5. The AI connector can use it when it can use its neighbours.
Finish one thing fully before the next. A half feature is not merged.

Bugs you meet are fixed too: prove the bug, write the check, watch it fail, fix it, watch it pass. Never
weaken, skip or delete a check to get green.

## Running Fission

- `tools/fission180/get_freecad.sh` fetches FreeCAD 1.1.4 into `.fission180-cache/freecad`.
- `tools/fission180/run_tests.sh --freecad .fission180-cache/freecad --only unit|golden|headless|scenarios
  [--scenario a,b] [--repeat N] [--stress] --out DIR`. Long suites in the background.
- GUI scenarios: `src/Mod/Fission180/Fission180Tests/gui/scenarios/`. Copy the style of a close one. No fixed
  waits (`tools/fission180/check_waits.py` must pass).

## Your report

`docs/fission180/dev/hunt-reports/AREA.md`: **Next** (on top), **Built** (what, how to try it, the check that
proves it, which gap IDs it closes), **Fixed**, **Closed already**, **Not done, not confirmed**, **Tests
run** (the summary lines as printed), **Change list** (one plain line per thing a person would notice).
Before you finish: merge `origin/develop`, run the suites of your area again, push, and end with a few
lines: what is built, what is open, whether everything you ran was green.
