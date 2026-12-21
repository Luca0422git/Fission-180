<!-- A copy of docs/fission180/dev/hunt-brief.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# The bug hunt of 2026-12-21: the brief every hunter follows

Fission 180 is a FreeCAD 1.1.4 fork that aims at Autodesk Fusion parity. Its owner, Luca, is a
beginner: write everything he will read in plain words. What he asked for: "MEGA COOK and SWARM the
hell out of bug fixing. I need a PERFECT product by the end of this. Leave no stone unturned", and
"Make sure sketching is as foolproof and dumby resistant as possible".

You are one of many hunters working at the same time, each on one area. Your first message names
your AREA and BRANCH. The parent session merges the branches, runs everything together and releases.

## Your branch

- Read `CLAUDE.md`, the newest three entries of `MEMORY.md` and `docs/fission180/dev/lessons.md`.
  Follow them, except where this page says otherwise.
- Work only on BRANCH. If `origin/BRANCH` exists, an earlier hunter began: check it out, read its
  `docs/fission180/dev/hunt-reports/AREA.md`, merge `origin/develop` into it and carry on from there.
  Check what it claims before you build on it. If it does not exist, make it from `origin/develop`.
- Never push to `develop` or `Release`, never open a pull request, never start a release or a build.
- **Every commit message has `[skip ci]` on a line of its own.** Every push to any branch starts
  GitHub's full 75 minute test run; two dozen hunters would block the release run for hours.
- Commit and push after each fix that passes its checks, so that nothing is lost.
- Do not touch `CHANGELOG.md`, `MEMORY.md`, `VERSION`, `_FALLBACK_VERSION` or `lessons.md`: put what
  belongs there into your report. Do not commit generated files (`src/Mod/Fission180/docs/ai/`, the
  parity checklist): the parent makes them again after merging. This keeps the merges clean.

## What you may change

- Fission 180's own files: `src/Mod/Fission180/`, `tools/fission180/`, `docs/`. Not FreeCAD's C++, not
  `tools/fission180/android/` (the Android app's shell): the next release is a patch, which carries
  only Fission's Python module. A fix that needs more goes in your report as "needs a full build".
- Every log line starts with `[Fission 180]`. No exception escapes a command, a timer or an event
  handler. Copy Fusion's behaviour, never its assets, wording or code.
- Fix the bugs you find, also those outside your area (say so in the report). Another hunter may be
  changing the same file: keep changes small and to the point, no reformatting, no renames.

## How to hunt

1. Use Fission as a careless beginner would: the wrong order, zero, tiny, huge and negative values,
   double clicks, clicking nothing, Esc half way, Undo and Redo after every step, switching tools half
   way, closing dialogs, saving and opening again. What a person meets in their first hour matters more
   than a rare corner.
2. **Prove the bug, then fix it.** Write the check first and watch it fail for the reason you think.
   Fix it. Watch it pass. A cause you have not shown is a guess: do not ship guesses. (Earlier today a
   guessed fix for one flaky test, a guard against a held key, broke at least four sketch tests, and
   another "fixed" a stock height that went on being wrong.) If you cannot make it fail, write "not
   reproduced" in the report, with what you tried.
3. Look for tests that already describe the behaviour before you change it. Never weaken, skip or
   delete a check to get green. When a check is really out of date, say why in the commit.
4. After each fix run the existing tests around it, not only your own: search the scenarios and unit
   tests for the module you changed.
5. When the area runs dry, go deeper: rarer paths, bigger designs, combinations with other tools.

## Running Fission

- `tools/fission180/get_freecad.sh` fetches FreeCAD 1.1.4 into `.fission180-cache/freecad`.
- `tools/fission180/run_tests.sh --freecad .fission180-cache/freecad --only unit|golden|headless|scenarios
  [--scenario a,b] [--repeat N] [--stress] --out DIR`. Its header explains the rest. Run long suites in
  the background.
- GUI scenarios: `src/Mod/Fission180/Fission180Tests/gui/scenarios/`, one file each, on the harness in
  `Fission180Tests/gui/harness.py`. Copy the style of a close one. No fixed waits
  (`tools/fission180/check_waits.py` must pass).
- The AI tools without a window: `Fission180Tests/headless/`.

## Your report

Keep `docs/fission180/dev/hunt-reports/AREA.md` up to date on your branch as you go. Sections: **Fixed**
(what went wrong in plain words, how to reproduce it, the cause, the commit, the check that failed
before), **Found, not fixed** (and why), **Not reproduced**, **Tests run** (the summary lines as they
were printed, failures too), **Change list** (one plain line per fix a person would notice).

Before you finish: merge `origin/develop`, run the suites of your area once more, push. Then end with a
message of a few lines: how many fixed, how many open, whether everything you ran was green. The parent
reads the report file, not a long message.
