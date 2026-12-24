# Update lines Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fission 180's updater follows a chosen line (Fission 180 or Experimental: VR), so Luca switches to the VR branch in Settings and gets its builds through Update now.

**Architecture:** Lines live in `version_core.LINES` (id, tag prefix, label). A file `LINE` next to `VERSION` says which line a program is. `update_core` keeps only the chosen line's releases and marks a cross-line answer as a switch; `update_ui` shows it; `prefs_core` adds the hidden-until-unlocked setting. Workflows learn the VR tag prefix; a new workflow publishes a finished VR build when Luca taps it.

**Tech Stack:** Python 3.11 (FreeCAD 1.1.4, PySide), GitHub Actions, `gh`.

**Spec:** `docs/superpowers/specs/2026-12-10-update-lines-design.md`

## Global Constraints

- Line ids and tag prefixes: `main` → `fission180-v`, label "Fission 180"; `experimental-vr` → `fission180-exp-vr-v`, label "Experimental: VR".
- VR versions: `<develop version>.vr.<n>` (`0.1.0-beta.4.3.2.vr.1`).
- Settings keys (group `User parameter:BaseApp/Preferences/Mod/Fission180`): `UpdateLine` (String), `ShowExperimentalLines` (Bool, default False).
- VR releases: `--prerelease --latest=false`, never move `Release`, at most 3 kept (older deleted with `--cleanup-tag`), never touch a `fission180-v` release.
- Work on `develop`; FreeCAD files untouched; log lines `[Fission 180]`; no exception escapes a command, timer or handler.
- Old installs (today's `parse_releases`) must ignore every VR tag.

## Review Focus

1. A normal install (old or new) is never offered a VR release unless the person chose the VR line → unit test on a mixed release list for old and new code (Task 1, Task 2).
2. Switching back from VR to main when main's newest version sorts lower than the installed VR version → offered as a switch, full installer (Task 2).
3. GitHub's list holds only VR releases in its first page → new code still finds main releases (asks for 50) (Task 2).
4. A VR build whose `LINE` file is missing (e.g. a quick update from develop installed on it) → the program reads `main`; the VR release workflow refuses a commit without `LINE` = `experimental-vr` (Task 4).
5. Pruning deletes only VR releases, the oldest first, keeping 3 (Task 4, a dry-run test of the selection in `vr_release.py`).

---

### Task 1: Lines in version_core

**Files:** Modify `src/Mod/Fission180/fission180/version_core.py`; Test `src/Mod/Fission180/Fission180Tests/unit/test_version_core.py`

**Interfaces — Produces:** `LINES` (dict id → {"prefix", "label"}), `MAIN = "main"`, `EXPERIMENTAL_VR = "experimental-vr"`, `line_of(tag) -> str | None`, `tag_for(text, line=MAIN) -> str | None`, `canonical(text)` also accepts any line's prefix, `line_label(line) -> str`, `clean_line(value) -> str` (unknown → `MAIN`).

- [ ] Tests: `line_of("fission180-exp-vr-v0.1.0-beta.4.3.2.vr.1") == "experimental-vr"`, `line_of("fission180-v0.1.0-beta") == "main"`, `line_of("junk") is None`; `tag_for("0.1.0-beta.4.3.2.vr.1", "experimental-vr") == "fission180-exp-vr-v0.1.0-beta.4.3.2.vr.1"`; `canonical` of the VR tag gives the version; `newer("0.1.0-beta.4.3.2.vr.1", "0.1.0-beta.4.3.2")`.
- [ ] Implement (the VR prefix must be tested before `fission180-v`... they do not overlap: `fission180-e` vs `fission180-v`).
- [ ] Run `tools/fission180/run_tests.sh --only unit`; commit.

### Task 2: The updater follows a line

**Files:** Create `src/Mod/Fission180/LINE` (not on develop: absent means main); modify `fission180/__init__.py` (`program_line()` reads `LINE`, default `main`), `fission180/update_core.py`; Test `Fission180Tests/unit/test_update_core.py`.

**Interfaces — Consumes:** Task 1. **Produces:** `parse_releases(data, line=None)` (entries get `"line"`; `line=None` keeps only main, as today), `check(installed_version, channel, get=None, line=MAIN, installed_line=MAIN)` → `{"status": "newer" | "switch" | "current", "release"}`, `releases_url()` asks `per_page=50`, `plan(installed, release, layout)` with `installed["line"]`: never "module" when `release["line"] != installed["line"]`.

- [ ] Tests: old rule safety (a copy of beta.4.3.1's `parse_releases` behavior = today's function called with no line) drops VR tags; same-line newer → "newer"; other line → "switch" even with a lower version; nothing in the chosen line → "current"; Stable only ignored on the VR line; plan across lines with equal core → installer.
- [ ] Implement; run unit tests; commit.

### Task 3: Settings, Diagnostics, the update window

**Files:** Modify `fission180/prefs_core.py` (option `update_line`, kind choice, store `UpdateLine`, choices from `LINES`, new `_option(..., shown="")` field: `"experimental_lines"`), `fission180/preferences_ui.py` (skip an option whose `shown` is set and `update_ui.lines_shown()` is False), `fission180/update_ui.py` (`line()`, `lines_shown()`, switch handling in `available()`/`pending()`/`_answer_available`, a check right after `UpdateLine` changes via the option's `apply`), `fission180/diagnostics.py` (checkable button "Experimental update lines" storing `ShowExperimentalLines`; report line "Update line: <label>"). Tests: `Fission180Tests/unit/test_prefs_core.py`; scenario `Fission180Tests/gui/scenarios/update_lines.py` with `tools/fission180/fake_release_server.py` serving one main and one VR release.

**Interfaces — Produces:** `update_ui.line() -> str`, `update_ui.lines_shown() -> bool` (True when `ShowExperimentalLines` or `program_line() != "main"`).

- [ ] Tests (unit): the option exists, default = program line, `shown == "experimental_lines"`. Scenario: setting hidden at first; Diagnostics button shows it; choosing VR → the answer box says "Switch to Experimental: VR <version>"; choosing Fission 180 again → current.
- [ ] Implement; run unit + `--scenario update_lines` + the existing update scenarios; commit.

### Task 4: Publishing VR releases

**Files:** Modify `tools/fission180/make_release_files.py` and `tools/fission180/patch_release.py` (`--line`, tags via `version_core.tag_for(v, line)`; patch_release's `releases_of` keeps one line), `.github/workflows/fission180-build.yml` (tag from `LINE`; tag-push trigger also `fission180-exp-*`), `.github/workflows/fission180-patch-release.yml` (input `line`; VR: checkout `experimental-vr`, no `Release` move, `--latest=false`, prune); create `tools/fission180/vr_release.py` (`prune(releases, keep=3) -> [tags to delete]`, `pick_run(runs) -> run`), `.github/workflows/fission180-vr-release.yml`; tests `Fission180Tests/unit/test_release_tools.py` (or the existing release-tool tests).

- [ ] Tests: `prune` keeps the 3 newest VR, never returns a `fission180-v` tag; make_release_files accepts a VR tag with `--line experimental-vr` and refuses it without; patch_release picks a VR base only from VR releases.
- [ ] Implement; `python3 -c "import yaml"`-parse the workflows (or `actionlint` if present); run unit tests; commit.

### Task 5: Ship

- [ ] `VERSION` and `_FALLBACK_VERSION` → `0.1.0-beta.4.3.2`; CHANGELOG "### Added" line; docs: `docs/fission180/quick-update.md` (a section "Experimental lines"), `docs/fission180/patch-release.md` (line input, the VR release tap); regenerate AI docs (`tools/fission180/make_ai_docs.py`); MEMORY.md. Full unit run; push `develop`; tell Luca when Fission 180 tests are green so he runs the patch release.
- [ ] `experimental-vr`: merge `develop`, add `LINE` (`experimental-vr`), VERSION/fallback `0.1.0-beta.4.3.2.vr.1`, push, start the full build; when green, tell Luca to tap Fission 180 VR release.
