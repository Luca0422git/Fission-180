# Update lines: switch Fission 180 to Experimental VR from its own Settings

Status: Luca's three answers in (2026-12-10: "go with your picks on all three"); awaiting his OK of
the whole document.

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
   the program's own line). It is shown only when Diagnostics > **Show experimental update
   lines** is on (`ShowExperimentalLines`, off by default), or when the program is itself on an
   experimental line (so the way back is always visible). Luca, 2026-12-10: hidden for others,
   because VR releases are less tested than normal ones. The existing Stable only / Betas too
   stays, and applies to the `main` line only (every VR release is a test version).
4. **The check** (`update_core.check`): takes the chosen line. Same line: as today, newest
   release of that line newer than the installed version. Other line: the newest release of
   that line, whatever its number, marked as a switch so the window says "Switch to
   Experimental: VR 0.1.0-beta.4.3.1.vr.1" (or "back to Fission 180 ...") rather than "newer".
   `plan()` is unchanged: a different core id gives the full installer by itself.
5. **Publishing VR releases** (a cloud session cannot create tags, MEMORY.md "Sandbox limit at
   release time"; so publishing is Luca's tap, like the patch release today):
   - Full build: Claude starts `fission180-build.yml` on `experimental-vr` (workflow_dispatch,
     nothing published, as now). New workflow **Fission 180 VR release**
     (`fission180-vr-release.yml`), started by Luca: input `run` (a build run id; empty = the
     newest successful build run on `experimental-vr`). It checks that run succeeded on
     `experimental-vr`, that the commit's LINE is `experimental-vr` and its VERSION is not
     released yet, downloads that run's artifacts (installer, portable, AppImage, quick update),
     makes `fission180-release.json` and the notes with the VR line, and publishes
     `fission180-exp-vr-v<version>` on that commit (`gh release create --target <sha>
     --prerelease --latest=false`). No rebuild: about a minute.
   - Quick release (`fission180-patch-release.yml`): an input **line** (`main` default,
     `experimental-vr`). For the VR line it checks out `experimental-vr`, bases on the newest VR
     release with the same core, tags `fission180-exp-vr-v<version>`, publishes as a
     pre-release with `--latest=false` and does NOT move `Release`. `main` behaves exactly as
     today.
   - **At most 3 VR releases** (Luca, 2026-12-10): both publishing paths, after publishing, delete
     the VR releases older than the 3 newest, with their tags (`gh release delete --cleanup-tag`).
     Installs in the field read only the 10 newest releases (`LIST_LIMIT`), so this keeps normal
     releases in their sight. Never touches a `fission180-v` release.
   - `Release` is never moved for the VR line; the `main` line keeps Luca's green light.
6. **Getting there** (Luca's order): the line support goes to `develop` and out as a patch
   release of the normal line (0.1.0-beta.4.3.2, Luca runs it as usual). `experimental-vr` merges
   `develop`, gets `LINE` and VERSION `0.1.0-beta.4.3.2.vr.1`; Claude starts its full build and
   Luca taps Fission 180 VR release. Then Luca turns on Diagnostics > Show experimental update
   lines, picks Experimental: VR, and Update now installs the VR build.
7. **Tests**: unit tests for tags of both lines, old-install safety (today's `parse_releases`
   must ignore a VR tag: a test runs the beta.4.3.1 copy of the rule on a mixed list), switching
   both ways, the setting's default; the update scenarios get a fake release server with both
   lines (`tools/fission180/fake_release_server.py`).

## Left to the builder

- Wording of the switch message and the About/Diagnostics line, in Fission 180's plain style.
- How `make_release_files.py` and `patch_release.py` take the line (an argument is enough).
- Whether `UpdateLine` is shown as a combo box or radio buttons (follow the existing options).

## Calls Claude made (Luca can overrule)

- The VR tag prefix `fission180-exp-vr-v` and versions `<develop version>.vr.<n>`.
- New code fetches more than 10 releases (pages until both lines are found); old installs can't.
- A line switch ignores Later/skip for the other line's version and checks right after the
  setting changes; Stable only has no effect while on the VR line.
- `plan()` also refuses the module update across lines even if the core ids matched.
- The VR release workflow defaults to the newest green VR build, so Luca's tap needs no input.
