# Update lines: switch Fission 180 to Experimental VR from its own Settings

Status: draft for Luca's approval (2026-12-10).

## Intent

Luca (2026-12-10): "is there a way to add a 'choose release branch' button in the settings so we
can send a quick update to fission. Then we could switch to experimental VR, and update fission
on that branch" ... "id perfer to be able to switch to experimental vr and download the big
updates through fission instead of getting the download from github every time."

Today a VR build means: open GitHub > Actions, find the run, download a 400-500 MB artifact,
unzip or install it by hand, every time. Fission 180 already has an updater (Help > Check for
Updates, the daily check, Update now) that downloads, verifies and installs releases by itself,
small module updates or the full installer. Luca wants that updater to follow the VR branch
when he asks it to, and the normal Fission 180 again when he switches back.

Success: Luca's normal Fission 180 gets one quick update; in Settings he picks
**Updates from: Experimental: VR**; Fission offers and installs the VR build itself; from then
on every VR build (full or quick) reaches him through Update now. Picking **Fission 180** again
brings the normal version back the same way.

## Goals

- A setting **Updates from** with the lines Fission 180 knows: **Fission 180** (the normal line,
  today's behavior) and **Experimental: VR**.
- The updater offers the newest release of the chosen line, and installs it with the machinery
  it has today: the module update when the compiled part (core id) is the same, the full
  installer otherwise (Windows); the AppImage swap on Linux. Same SHA-256 checks.
- Switching lines offers the other line's newest release even when its version number is not
  higher than the installed one (a switch, not an upgrade).
- Builds of the VR branch can be published as releases of the VR line: a full build (started by
  Claude, Luca: "Start the 4 hour builds yourself") and a quick (patch) release when only Python
  changed.
- The program knows which line it is: the About / Diagnostics text names it ("Experimental: VR").

## Non-goals

- Downloading Actions artifacts (approach B: needs a GitHub token; Luca chose A).
- Typing an arbitrary branch name: the lines are a fixed list in the code; a future experiment
  adds one line to that list.
- Keeping the normal and the VR Fission 180 installed side by side: a switch replaces the
  install, like any update (settings and designs are untouched, they live in the user folder).
- Changing how normal releases are made: `develop`, `Release`, the `fission180-v<version>` tags
  and Luca's green light for them stay exactly as they are.

## Anti-goals (failure even if it "works")

- A normal Fission 180 out there, of any version, is offered a VR build without choosing the VR
  line. Old installs already in the field must ignore VR releases by themselves.
- A VR release becomes GitHub's "Latest release", or moves the `Release` branch.
- A failed or cancelled switch leaves Fission 180 broken: the updater's existing rollback
  (module backup; installer only replaces on success) must cover switches too.

## Constraints found in the code

- `update_core.parse_releases` keeps only tags starting with `fission180-v` that parse as a
  version; `choose` offers only versions newer than the installed one; the channel setting
  (`UpdateChannel`: Stable only / Betas too) filters pre-releases. Old installs run this code.
- So a VR tag must NOT start with `fission180-v` (an old install on "Betas too" would parse
  `fission180-v0.1.0-beta.4.3.1.vr.1` as a newer beta). VR tags: **`fission180-exp-vr-v<version>`**.
- Versions: the VR line's `src/Mod/Fission180/VERSION` is the develop version it is based on plus
  `.vr.<n>`: `0.1.0-beta.4.3.1.vr.1`, `.vr.2`, ... Semantic-version order already sorts these
  inside the line; merging a newer develop (`beta.4.3.2`) starts again at `.vr.1` and still
  sorts higher. `version_core` parses it today (pre-release identifiers `beta.4.3.1.vr.1`).
- The build workflow publishes only for a tag push whose tag is `fission180-v` + VERSION, as a
  pre-release when the version has a `-`. The patch release workflow always takes `develop`,
  bases on the last full release with the same core, and fast-forwards `Release`.
- The program's core id is baked in at build time (`fission180/core_info.py`); the line will be
  baked in the same way, from a file in the source tree.
- The Settings option lives in `prefs_core.py` (`update_channel`, group "Updates").

## The design (decided with Luca: approach A)

1. **Lines, in one place** (`update_core.LINES`): `main` (tag prefix `fission180-v`, label
   "Fission 180") and `experimental-vr` (tag prefix `fission180-exp-vr-v`, label
   "Experimental: VR"). `version_core` learns to read a version from a tag of any known line
   and to say which line a tag belongs to.
2. **Which line this program is**: a file `src/Mod/Fission180/LINE` holding the line id. Absent
   (develop, every release so far) means `main`; on `experimental-vr` it says `experimental-vr`.
   Read at run time like VERSION (`fission180.program_line()`), so a quick update carries it.
3. **The setting**: Settings > General > Updates gets **Updates from** (`UpdateLine`, default:
   the program's own line). The existing Stable only / Betas too stays, and applies to the
   `main` line only (every VR release is a test version).
4. **The check** (`update_core.check`): takes the chosen line. Same line: as today, newest
   release of that line newer than the installed version. Other line: the newest release of
   that line, whatever its number, marked as a switch so the window says "Switch to
   Experimental: VR 0.1.0-beta.4.3.1.vr.1" (or "back to Fission 180 ...") rather than "newer".
   `plan()` is unchanged: a different core id gives the full installer by itself.
5. **Publishing VR releases**:
   - Full build (`fission180-build.yml`): a tag push `fission180-exp-vr-v<version>` builds and
     publishes, checking the tag equals the VR prefix + VERSION and that LINE says
     `experimental-vr`; always `--prerelease --latest=false`; the `Release` branch is never
     touched (the build workflow does not touch it today either).
   - Quick release (`fission180-patch-release.yml`): an input **line** (`main` default,
     `experimental-vr`). For the VR line it checks out `experimental-vr`, bases on the newest VR
     release with the same core, tags `fission180-exp-vr-v<version>`, publishes as a
     pre-release and does NOT move `Release`. `main` behaves exactly as today.
   - Who: for the VR line Claude tags/starts them (Luca's standing go-ahead for VR builds). The
     `main` line keeps Luca's green light.
6. **Getting there** (Luca's order): the line support goes to `develop` and out as a patch
   release of the normal line (0.1.0-beta.4.3.2); `experimental-vr` merges `develop`, gets
   `LINE` and VERSION `0.1.0-beta.4.3.2.vr.1`, and Claude publishes its first full VR release.
   Then Luca switches in Settings and Update now installs the VR build.
7. **Tests**: unit tests for tags of both lines, old-install safety (today's `parse_releases`
   must ignore a VR tag: a test runs the beta.4.3.1 copy of the rule on a mixed list), switching
   both ways, the setting's default; the update scenarios get a fake release server with both
   lines (`tools/fission180/fake_release_server.py`).

## Left to the builder

- Wording of the switch message and the About/Diagnostics line, in Fission 180's plain style.
- How `make_release_files.py` and `patch_release.py` take the line (an argument is enough).
- Whether `UpdateLine` is shown as a combo box or radio buttons (follow the existing options).

## Open (asked Luca 2026-12-10, after the builder check)

1. Who publishes VR releases: a cloud session cannot create tags (MEMORY.md, "Sandbox limit at
   release time"), and a workflow making the tag for Claude was refused as a bypass. Proposal:
   Claude starts the VR build unpublished; Luca taps "Fission 180 VR release" (publishes that
   run's files, no rebuild), or the patch release with line = VR. Step 5 changes accordingly.
2. Installs in the field only read the 10 newest releases (`LIST_LIMIT`): many VR releases would
   hide normal ones. Proposal: keep only the 3 newest VR releases (publishing deletes the oldest);
   alternative: a separate public repository for VR releases (Luca creates it).
3. Who sees the line: proposal, hidden until Diagnostics > "Show experimental update lines".
