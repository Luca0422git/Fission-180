# Fission 180: instructions for Claude sessions

Fission 180 is a fork of FreeCAD that aims for Autodesk Fusion-level parametric CAD.

Before doing anything else in a session:

1. Read `MEMORY.md` (progress, decisions, known issues, what is next).
2. Read `docs/fission180/feature-outline.md` (the spec; sections 0-5 are mandatory).
3. At the end of the session, update `MEMORY.md` (status checkboxes, findings, session log).

Rules that are easy to forget:

- Work on and push to the `develop` branch (Luca's choice), whatever branch name the session
  was given. Do not open pull requests unless Luca asks.
- `Release` holds released builds only: it is fast-forwarded to a tested `develop` commit, and
  tagged `fission180-v<version>`, only when Luca gives the green light for that release. Never
  commit to it directly or force-push it (`docs/fission180/dev/briefs/beta-release.md`).
- Bug fixes in Fission 180's own files go out as **patch releases** (no 4-hour build): set the next
  number in `src/Mod/Fission180/VERSION` (`0.1.0-beta.2` -> `0.1.0-beta.2.1`) and its
  `_FALLBACK_VERSION`, add its CHANGELOG section, push `develop`; when the tests are green on that
  commit and Luca has said to release it, **Claude starts Actions > Fission 180 patch release
  itself** (`gh api` dispatch: the command is in `docs/fission180/dev/lessons.md`), which tags,
  publishes and moves `Release`. Do not send Luca to the Actions tab
  (`docs/fission180/patch-release.md`).

- New code goes in `src/Mod/Fission180/`. Any change to FreeCAD's own files gets a `FISSION180:`
  comment and an entry in `docs/fission180/core-patches.md`.
- Every Fission 180 log line is prefixed `[Fission 180]`. Never let an exception escape a command,
  timer or event handler.
- The owner is a beginner: explain changes in plain language.
- Real FreeCAD can run in the sandbox: `tools/fission180/get_freecad.sh` then
  `tools/fission180/run_tests.sh` (unit tests, golden models, GUI smoke test under xvfb).
- Copy Fusion's behavior, never its assets, wording or code.
- The project was called **SciForge** until 0.1.0-beta.3.2.1 (renamed 2026-11-04). People see
  "Fission 180"; code and files say `Fission180` / `fission180`. The old name stays only where
  old designs, settings, keys and installs are read: `fission180/legacy.py`,
  `secrets_store.OLD_SERVICE`, the installer's `Fission180RemoveSciForge`, the tags of releases
  published as SciForge (`sciforge-v...`) and `Fission180Tests/fixtures/before_rename_*.FCStd`. Keep them.

Lessons learned the hard way (the stories and commands: `docs/fission180/dev/lessons.md`; add to it):

- Luca wants results, not instructions: do what you can do yourself (builds, releases, checks).
- Builds: the Linux half runs on Luca's home server, always (`linux_runner=home-server` on every
  dispatch of `fission180-build.yml`; never `github` unless Luca says so for that run). Windows has
  no home machine yet and stays on GitHub's. Tag builds follow the repository variable
  `FISSION180_SELF_HOSTED` (`true` = the server): check a tag build's Linux job ran on `grid-server`.
- A full release is built once: the test build on `develop` (above); when it is green and Luca has
  said to release it, Claude starts Fission 180 patch release with `build=<that run>`, which tags,
  publishes those tested files and moves `Release` (`docs/fission180/patch-release.md`, "A full
  release from a tested build"). Luca pushes no tags.
- Anything that must look like a real thing (a controller, a device): start from a reference
  (an openly licensed model, photos, measurements), never from memory; compare the result with
  it before showing Luca; layout tests come from the reference's data. Low poly means low.
- Code that only runs on Windows (ctypes names, DLLs): check it against the published Windows
  build; the sandbox is Linux.
- A new text for people: `tr("whole sentence with {places}")` / `trn()`, then `tools/fission180/languages.py check`, `lost` and
  `update` (`docs/fission180/languages.md`; `test_languages.py` fails on an unmarked text).
- GUI tests: no fixed waits (`check_waits.py`, run it before pushing); time-based behaviour
  reads a clock the test drives. A flaky test has a cause: find it before retrying.
- VR work (`experimental-vr`): after merging parallel work run `tools/fission180/xr_check.sh` too
  (some VR checks run only there).
- Before a release: tests green on that exact commit, then push nothing to that branch until it
  has finished (a push restarts the tests and moves what the release takes).
- `gh release download` / `gh pr` (GraphQL) are refused here: use `gh api` REST.
