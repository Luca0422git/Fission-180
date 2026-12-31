<!-- A copy of docs/fission180/patch-release.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Patch releases: a bug fix out without the 4-hour build

Most bugs are in Fission 180's own Python files, not in the compiled FreeCAD program underneath.
A fix like that does not need the 4-hour build. A **patch release** publishes it as a new
version, for example `0.1.0-beta.2.1`, and every Fission 180 out there offers **Update now**: a
small download (44 MB for 0.1.0-beta.6.0.1; on Linux the whole AppImage) that installs itself and restarts Fission 180. Nobody unzips anything.

A **full release** (a full build) is only needed when the compiled program changes, or for a big
release you want built from scratch. Its build runs once, as the test build; the release then
publishes that tested build's files (below).

A new beta whose changes are all in Fission 180's own files (0.1.0-beta.3: simulation, Auto
Timeline and VEX, nothing compiled) can go out the same quick way: its notes then start with
"Built on 0.1.0-beta.2's program" instead of "A patch release".

## What you do

1. Claude fixes the bug on `develop`, sets the new number in `src/Mod/Fission180/VERSION`
   (`0.1.0-beta.2` becomes `0.1.0-beta.2.1`, then `.2`, ...) and writes what was fixed in
   `CHANGELOG.md` (only a "### Fixed" list: the release notes say "A patch release" by
   themselves). Several fixes can go into one patch.
2. **Actions > Fission 180 tests** goes green for that commit (about 75 minutes).
3. You say "release it" (in chat), and Claude starts **Fission 180 patch release** itself
   (the command is in `docs/fission180/dev/lessons.md`). You can still start it yourself on
   GitHub (**Actions > Fission 180 patch release > Run workflow**); the patch is always
   `develop`'s newest commit.
4. About an hour and a quarter later (the finished Linux program is tested once more) the new version is on the Releases page, and Fission 180 offers it
   (at its next start, or right away with **Help > Check for Updates**). Claude checks that it
   arrived and tells you.

Untick **publish** for a trial run: everything is built and checked, nothing is published.

## What it does by itself

- **Refuses** (with a red message saying why) when the number in VERSION is already released or
  not newer, when CHANGELOG.md has nothing for it, when the tests are not green on that commit,
  or when the compiled program changed since the last full release (then a full release is
  needed).
- Takes the last full release's Windows portable build and Linux AppImage, puts the new
  Fission 180 files in, makes the Windows installer from that, and runs the golden models on
  Windows and the start-up, golden and journey tests on Linux.
- **The Quest and Android app (APK):** takes the last full release's APK, puts the new Fission
  180 files in, gives it the new version number, signs it with your key and checks it on your
  home server (the same app checks and Android 14 and 10 emulator runs a full build's APK gets;
  a few minutes). A release from before APKs went out with releases (0.1.0-beta.4.5.0) has none
  on its page: it then takes the APK of the newest green full build with the same compiled
  program, and if there is none either, the patch goes out without an APK and the run says so.
  A change to the APK's own parts (`tools/fission180/android/`: the app shell, its libraries)
  needs a full release, like a change to the compiled program.
- Publishes the release (and its tag: no Codespace step), then moves the `Release` branch to
  the commit.

## A full release from a tested build (no second compile)

When the compiled program changed, the release needs a full build. That build is made **once**,
as the test build, and its files are what is published:

1. Claude starts **Fission 180 build** on `develop`'s release commit (Linux on Luca's home server:
   `linux_runner=home-server`; Windows on GitHub's machines, reusing the compiled results the last
   build on `develop` saved). Everything runs: both platforms, their tests, all GUI scenario parts.
   **Fission 180 tests** has to be green on the same commit too, and runs only by itself when that commit
   was pushed without `[skip ci]`: Claude looks that such a run exists when the build starts, not when it is over.
2. When it is green and Luca has said to release it, Claude starts **Fission 180 patch release**
   from `develop` with `build` = that build run's number. It makes the same checks as a patch
   (version, CHANGELOG.md, tests green, `Release` can move) plus the tested build's own
   (`tools/fission180/tested_build.py`: green, both platforms, every GUI scenario part ran and
   passed, its files still there), renames the files as a tag build names them
   (`Fission180_v<version>-...`), makes the tag on the tested commit, publishes the release and
   moves `Release`, in minutes. Nobody pushes a tag by hand; nothing is compiled again.

```
gh api -X POST repos/Luca0422git/Fission-180/actions/workflows/fission180-patch-release.yml/dispatches \
  -f ref=develop -f 'inputs[build]=<run number>' -f 'inputs[publish]=true'
```

(`inputs[publish]=false` first for a trial run: everything checked, the files and notes in the
run, nothing published.) A tag pushed by hand still works: its own run of **Fission 180 build**
finds the tested build of the same commit and publishes its files without compiling
(`.github/workflows/fission180-build.yml`, job `tested`); without a tested build of that commit
it builds and publishes as before (hours).

A patch release's tag no longer starts a full build either: the tag's run sees the release is
already published and builds nothing (before 0.1.0-beta.4.5.0 each one compiled for 3 to 4 hours and
then failed at its last step).

## Who gets what

- **Windows, installed or portable:** Update now (Help > Check for Updates, or the update icon
  at the top right). About 44 MB, a minute or two.
- **Linux AppImage:** Update now too (from 0.1.0-beta.3.3.6 on): the whole AppImage comes down
  (a few hundred MB), is checked, and replaces the old file when Fission 180 closes; Fission 180
  starts again. An AppImage older than 0.1.0-beta.3.3.6, or one in a folder Fission 180 cannot
  change, opens the Releases page instead: download the new one there.
- **Quest and Android:** download the new `.apk` from the patch's page on the device itself (on
  the Quest, in the headset's browser) and open it: it installs over the app and keeps your
  designs and settings. The app does not update itself yet.
- **New people:** the downloads on the patch's page already contain the fix.

## The first time

GitHub only shows the **Run workflow** button for a workflow that is on the repository's main
branch, which is `Release`. The first patch therefore needs `Release` moved to `develop` once
(Claude does that when you say go); after that the button is always there.

## For Claude

`.github/workflows/fission180-patch-release.yml`; the checks and the base release:
`tools/fission180/patch_release.py` (unit tests: `Fission180Tests/unit/test_patch_release.py`); the
new module in the old downloads: `tools/fission180/repack_module.sh`; the notes say "A patch
release" (`make_release_files.py --patch-of`). A push to `develop` that changes these files runs a
trial by itself (without the APK: its jobs run only when started by hand, the home server's
rule). A full release from a tested build: `tools/fission180/tested_build.py` (unit
tests: `Fission180Tests/unit/test_tested_build.py`). The APK: jobs `android-base` (finds the base
APK: the base release's, `patch_release.py` output `base_apk`, else a green full build's artifact
with the same core) and `android` (home server: `tools/fission180/android/patch_apk.sh`, which runs
`tools/fission180/android/app/repack_apk.py`; unit tests `Fission180Tests/unit/test_repack_apk.py`).
The repacked `fission.zip` is byte for byte the one a full build makes from the same module
(checked on 0.1.0-beta.4.5.0's APK, 2026-12-17).

## The VR line (ended)

VR was tried on an update line of its own, **Experimental: VR** (branch `experimental-vr`, versions
`<develop version>.vr.<n>`, tags `fission180-exp-vr-v<version>`, published by a workflow of its
own and by this one's **line** choice). It joined the main line as **VR (beta)** in
0.1.0-beta.4.5.0 and the line ended: the VR release workflow and the **line** choice are gone,
`make_release_files.py` and `patch_release.py` refuse `--line experimental-vr`, and VR fixes go
out as normal releases of Fission 180 (a patch when only Fission 180's own files changed, the full
build when `src/Mod/Fission180XR` or anything else compiled changed). `src/Mod/Fission180/LINE`
says `main`. The merge brought VR's compiled part (at the merge, core id `cac9877a23`: VR's last
C++ commit, since the merged C++ is the VR branch's), which no release has: the first release after it,
0.1.0-beta.4.5.0, is a full build, and this workflow refuses a patch until that is out.

Installs still on the VR line (0.1.0-beta.4.3.2.vr.x) look only at `fission180-exp-vr-v` tags, so
they do not find 0.1.0-beta.4.5.0 by themselves: the person switches once (Updates from: Fission
180, `docs/fission180/quick-update.md`, "The VR line ended"). For them to find it without that, it
would take **one more release on the VR line**, nothing else:

- tag `fission180-exp-vr-v0.1.0-beta.4.5.0` on the commit of `fission180-v0.1.0-beta.4.5.0`,
  a pre-release that is not GitHub's "Latest release";
- the files of `fission180-v0.1.0-beta.4.5.0`, unchanged and with the same names (installer,
  portable `.7z`, AppImage, quick update zip, `fission180-release.json`, `SHA256SUMS.txt`).

A VR install then offers 0.1.0-beta.4.5.0 as a newer version of its own line and installs it with
the full installer or the AppImage (its compiled part differs, so never the quick update); the
installed 0.1.0-beta.4.5.0 is on the main line from then on. The same release also brings a
4.4.x install whose Updates from was set to Experimental: VR onto 0.1.0-beta.4.5.0. Not made by
default (the switch in Preferences is enough for the few VR installs); no workflow makes it, and
creating a release needs a token that may (Luca's own `gh` login, or `FISSION180_RELEASE_TOKEN` in
a one-off workflow run), once 0.1.0-beta.4.5.0 is published:

    R=Luca0422git/Fission-180; T=fission180-v0.1.0-beta.4.5.0; mkdir bridge
    gh api repos/$R/releases/tags/$T --jq '.assets[] | "\(.id) \(.name)"' |
      while read -r id name; do gh api -H "Accept: application/octet-stream" repos/$R/releases/assets/$id > "bridge/$name"; done
    sha=$(gh api repos/$R/commits/$T --jq .sha)
    gh release create fission180-exp-vr-v0.1.0-beta.4.5.0 --repo $R --target "$sha" --prerelease --latest=false \
      --title "Fission 180 0.1.0-beta.4.5.0 (VR is part of Fission 180 now)" --notes "VR joined Fission 180 as a beta: see $T." bridge/*

`Fission180Tests/unit/test_vr_line_ended.py` shows both ways with the update code those installs
run.
