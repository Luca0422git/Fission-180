# Rules for every helper of this round (2026-12-22, after 0.1.0-beta.4.5.3)

Project: Fission 180, a FreeCAD 1.1.4 fork that aims at Autodesk Fusion's behaviour. The owner is
Luca, a beginner. Read first: `CLAUDE.md`, the parts of `MEMORY.md` that name your area (grep, do
not read it whole: it is 10,000 lines), `docs/fission180/feature-outline.md` sections 0-5, and
`docs/fission180/dev/lessons.md` (the commands).

## The release is running: do not disturb it
- NEVER push, dispatch a workflow, tag, or call any GitHub write. NEVER commit on `develop`.
- Work only in your own worktree. First command there: `git checkout -B <your branch> deb9993daa`.
- Do not touch /home/user/Fission-180 itself or anybody else's worktree. No bare `git stash`.
- Do not edit: MEMORY.md, CHANGELOG.md, VERSION, `_FALLBACK_VERSION`, CLAUDE.md, and do not commit
  generated files (docs/fission180/parity-checklist.md, src/Mod/Fission180/docs/ai/** made by
  tools/fission180/make_ai_docs.py). Put CHANGELOG lines and notes worth keeping in your report.

## How code is written here
- New code in `src/Mod/Fission180/`. A change to FreeCAD's own files needs a `FISSION180:` comment and an
  entry in `docs/fission180/core-patches.md`; avoid it: compiled changes need a 4-hour build.
- Log lines start with `[Fission 180]`. No exception may leave a command, timer or event handler.
- Copy Fusion's behaviour, never its wording, icons, pictures or code. When unsure how Fusion behaves,
  look it up on the web (Autodesk's help, forum); say in the report when you could not confirm it.
- Texts for people: short, plain, no jargon. Match the style of the dialogs around it.
- Undo is one step per command; Cancel leaves nothing behind; save, close, reopen keeps the feature.
- Works with other steps after it, on several bodies, inside components, and with parameters.

## Tests
- Every fix or feature has a test that fails without it (check that: say so in the report).
- FreeCAD: /home/user/Fission-180/.fission180-cache/freecad (shared, read only).
  GUI checks: `tools/fission180/run_tests.sh --freecad /home/user/Fission-180/.fission180-cache/freecad
  --only scenarios --scenario a,b --out <your scratch folder>/x`; also `--only golden|unit|headless`.
  Unit tests: from src/Mod/Fission180, `python3 -m unittest Fission180Tests.unit.<name>`; those that need
  FreeCAD: `FISSION180_AI_NAMES=off FISSION180_FC_CMD="/home/user/Fission-180/.fission180-cache/freecad/squashfs-root/AppRun freecadcmd"`.
- The machine has 4 cores for 7 helpers: ONE FreeCAD at a time each, only the tests your change can
  reach, never the full suites. Prefer freecadcmd scripts to GUI scenarios where both prove the same.
- GUI tests: no fixed waits (`python3 tools/fission180/check_waits.py`). A flaky test has a cause: find it.

## Being economical
- Luca's allowance is limited: bounded list, no side quests, no sub-helpers, no long file dumps.
- Real bugs you meet in your area: fix them too (small ones), list the big ones.
- Commit in small steps on your branch, each commit working. End every commit message with:
  Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
  Claude-Session: https://claude.ai/code/session_01FXUmC61yiA69kiCkpNBTtJ

## Your report (under 40 lines)
1. Branch and last commit. 2. What works now, measured (before / after). 3. Tests added, and that they
fail without the change. 4. CHANGELOG lines in plain language. 5. Not done or not confirmed, honestly.
