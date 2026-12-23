# The tracks beyond Fusion parity: rules for whoever builds one (2026-12-23)

Luca's goal: "take Fission 180 beyond Fusion parity into the most universal modeling program." Hard stop: Thursday
2026-12-24, 17:00 Pacific (2026-12-25 01:00 UTC). No new track after noon Pacific that day (20:00 UTC).
Scope: `docs/fission180/feature-outline.md` 0, 7.18, 7.23 to 7.27 and 8.

## Luca's rules

1. A short spec first (`docs/fission180/dev/briefs/track-<letter>.md`, one page: what a person does, what they get, how it
   works inside, what is left out, how it is proven), committed before the code. Then the thinnest version that works
   from the ribbon and the AI connector to the exported file. Options after that.
2. Every new library: license checked against our LGPL code first, listed in `docs/fission180/third-party.md`. Best: none.
3. Every feature has: AI connector (MCP) tools, docs, undo, save and reopen, headless tests. No GUI test driven by
   timed clicks (a window check, where one is needed at all, is `paced_by="state"`).
4. Never fake a feature. What does not work is greyed out with the reason, or not there.
5. Checkpoints often. (Until 2026-12-23, 15:10 UTC: nothing to `develop`, Luca reviews each branch first. Since then, in Luca's
   words: "Just put the form release with everything else. Nothing needs my approval. Once it's done, release it." The
   coordinator joins the branches and releases them together as 0.1.0-beta.6.0; helpers still push to their own branch only.)

## How to work

- One worktree and one branch per track (your first message names them). Never touch another worktree, never
  `git stash`, never force-push. Commit every working step with `[skip ci]` in the message, push the branch at least
  every hour. The commit trailer is in your first message. No model names in anything you commit.
- Read first: `CLAUDE.md`, `docs/fission180/dev/lessons.md` (headings, then what touches your track),
  `docs/fission180/dev/parity-brief.md`, and the code next to yours: new dialogs, steps, AI tools and tests are made the
  way their neighbours are made.
- New code in `src/Mod/Fission180/` only. No change of FreeCAD's own files, no compiled code: there is no full build here.
- Log lines start with `[Fission 180]`; no exception leaves a command, timer or event handler. Numbers a person types go
  through the value boxes and `typed_number.py`; inch designs show inches.
- What needs SciPy, VTK, Gmsh or CalculiX checks for it and is greyed with the reason where it is missing (Quest, Android).
- Long work shows progress and can be stopped (Esc, Cancel), and never freezes the window.
- Copy Fusion's behaviour where it has the feature (its public help and forum: read, never its wording, icons or
  code). Say in the spec what is a guess.
- **Shared files** (`ribbon_config.py`, the catalogue's lists, `fusion-menus.txt`, `remaining-gaps.md`): add your lines, move
  nothing, so that the branches join. Not yours at all: `MEMORY.md`, `CHANGELOG.md`, `VERSION`, `CLAUDE.md`, the look
  pictures (`fixtures/look_baseline/`; a new entry in a ribbon drop-down makes them differ: say so in your report).
- After adding an AI tool: record its example (`FISSION180_DOCS_RECORD=1`, see `docs/fission180/dev/lessons.md`), then
  `python3 tools/fission180/make_ai_docs.py` until it says "0 written".

## The machine is shared

4 cores, 15 GB of memory, little disk for everybody. One FreeCAD at a time per track, started with `nice -n 10`; no
`--jobs` above 2; a check that takes minutes runs in the background while you go on. Never the whole unit set or all
scenarios: the coordinator has GitHub run those on your branch. Delete your test output. A measurement of speed is taken
twice, since others use the machine too.

## What counts as proof

A number from outside: a formula of a textbook, a volume worked out another way, a file read back by another reader.
Not "it ran" and not a number the code itself gave before. Try to break it: zero, negative, huge, thin, empty, two
bodies, a component, inches, a suppressed step, undo in the middle, save and reopen, an older design.

## At the end

`docs/fission180/dev/tracks/<letter>.md`, for Luca, who is a beginner and reads it to decide whether the branch goes in, in
plain language: what works (with the proof), what does not, what is next, decisions taken without asking, and
"look at it in five minutes" (exact clicks). Your last message to the coordinator: the same in at most 15 lines, with the commit.
