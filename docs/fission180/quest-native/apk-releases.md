# The Quest and Android app in every release

## In plain words (for Luca)

Until 2026-12-16 the app for the Quest and Android phones and tablets (the APK) was built by hand in a
Claude session and sent to you in the chat; it was on no download page, and the Android tools that
build it (about 19 GB) lived only on that session's machine. From 0.1.0-beta.4.5.0 on, the APK is part
of the release:

1. **Where it is:** on the release's GitHub page, next to the Windows and Linux files
   (`Fission180_v<version>-Android-arm64.apk`). Its notes say how to install it.
2. **How it is made (the goal):** the test build of a full release also builds the APK on your home
   server (job `android` of `fission180-build.yml`), and the release from that tested build publishes it
   with the PC files. A patch release (Fission's own files only) puts the new Fission files into the
   last full release's APK, gives it the new version number and signs it again, in minutes, the
   same way it does for the PC files; your home server checks it before it goes out.
3. **How you install it:** in the headset (or on the phone or tablet) itself: its browser downloads
   the `.apk` from the release page, you open the download and Android installs it over the earlier
   app and keeps your designs, because every APK is signed with the same key. No PC, no cable.
4. **Updates (from 0.1.0-beta.4.5.3 on):** the app looks for a newer release when it starts (once a
   day) and on Check for Updates, like the PC version. When one with an APK is out, a box in VR says
   "Fission 180 X is out." with one line of what changed, and **Update now** / **Later**. Update now
   has the headset's browser download the new APK; open the download and Android installs it over
   the app. Later: no box at the next starts until a newer version comes (Check for Updates still
   offers it). **Later still:** with the next full release the app installs the APK itself (Android
   then only asks you to confirm, as it does for every app that is not from a store).

## The steps, and where each stands

| Step | Who | State |
|---|---|---|
| Releases carry an APK when one is given (`make_release_files.py`, role `apk`, optional) | Claude | done 2026-12-17 |
| 0.1.0-beta.4.5.0's APK built in a session from the release commit (02eebfcdf2): check_apk, qemu Android 14 and 10 46/46 each; sha256 c2db8dfd...5ffc6f, versionCode 263510152. A session cannot upload it (its network passes only JSON to GitHub): sent to Luca, who attaches it to the release page | Claude, Luca | 2026-12-17 |
| The signing key as two GitHub Actions secrets | Luca | done 2026-12-17 |
| The home server set up for the Android build (below) | Master Control | done 2026-12-16 |
| Job `android` in `fission180-build.yml` (home server only; `tools/fission180/android/build_all.sh`), on by default (`android: also`); the release step waits for it and attaches the APK | Claude | done 2026-12-17: run #38 (50118841607), signed, check_apk, qemu Android 14 and 10 46/46, 6 minutes; full build #39 (50120258000) green with it, the dry-run release lists the APK |
| A tag build that compiles itself (no tested build of its commit) builds the APK too (`android` also runs on a tag push when `tested` found no build) | Claude | done 2026-12-17 |
| `tested_build.py` and the release from a tested build take the APK (its artifact Fission180-Android-*, renamed; a failed `android` job refuses the build) | Claude | done |
| The patch release puts the new module into the base release's APK (`tools/fission180/android/patch_apk.sh` + `app/repack_apk.py`: new `fission.zip` laid out as `stage.py` lays it out, a new install-plan stamp so the app unpacks the new files at its next start, versionCode and versionName raised in the compiled manifest, `zipalign`, `apksigner`), then `check_apk.sh` and the qemu runs on Android 14 and 10, on the home server (job `android` of `fission180-patch-release.yml`; the APK's checks and emulator roots are there). No APK on the base release: a green full build's APK with the same core; none: the patch goes out without one | Claude | done 2026-12-17: on 0.1.0-beta.4.5.0's APK here, the repacked `fission.zip` is byte for byte the full build's from the same module; repacked as 4.5.1: check_apk passed, qemu 46/46 on Android 14 and 10 |
| Changes to the app shell or its libraries (`tools/fission180/android/`) reach the APK only with a full release (a patch changes Fission's module only) | - | rule |
| The update check on Android offers the APK: at start (once a day) and on Check for Updates, the newest newer release with an APK (`fission180/android_update_core.py` + `android_update.py`, put in `update_ui`'s place by `quest_shell`, Quest and phone); a box "Fission 180 X is out." (+ the json's new `summary` line, `make_release_files.summary_line`) [Update now] [Later]; Update now hands the APK's address to the browser (`QDesktopServices.openUrl`, Android's ACTION_VIEW), which downloads it; Later keeps that version away until a newer one. Python only: ships in a patch | Claude, then a headset test by Luca | done 2026-12-21 (0.1.0-beta.4.5.3): unit tests, quest_mode_check.sh (N: fake GitHub, laser clicks), PC update scenarios unchanged |
| The app installs the APK itself (download in the app, then the install intent: `REQUEST_INSTALL_PACKAGES` in the manifest, a `FileProvider` and the intent in `FissionActivity`): the app shell changes, so a full release | Claude, then a headset test by Luca | next full release |

## The Meta Horizon Store (later; Luca has a developer account)

Luca (2026-12-17): "eventually, i want to put the APK on the quest store". What that means now:

- **One key for everything.** The store needs every update signed with the same key, forever. The
  key below (self-made, CN "Fission 180 debug", RSA, SHA384withRSA, valid until 2054; not Android's
  shared debug certificate, which stores refuse) signs the GitHub APKs and will sign the store's:
  people who installed from GitHub can then move to the store version without uninstalling.
  Never make a new key (`build_apk.sh` refuses to; `F180_NEW_SIGNING_KEY=1` only for a new app).
- **Store installs update through the store**, so on the Quest the store becomes the update route;
  the GitHub APK and the in-app update are for phones, tablets and sideloading.
- **To look at before a submission:** the app asks for all-files access
  (`MANAGE_EXTERNAL_STORAGE`, so designs go to the shared Documents folder: Luca's choice,
  2026-12-14); stores review that permission closely, and Meta's current rules decide whether designs
  must move to the app's own folder. Also Meta's VR checks (frame rate, controllers, the manifest's
  `com.oculus.*` entries, which the app has).

## The signing key (Luca, once)

Every APK must be signed with the same key, or Android refuses to install it over the earlier one
(and an uninstall would delete the app's settings). The key is the two files you were sent on
2026-12-14: `fission180-debug.keystore` and `fission180-debug.pass`. A Claude session cannot write
GitHub's secrets (its network refuses that page), so they go in by hand:

GitHub > the Fission-180 repository > **Settings** > **Secrets and variables** > **Actions** >
**New repository secret**, twice:

- `FISSION180_ANDROID_KEYSTORE`: the keystore file as base64 text. On Windows (PowerShell, in the
  folder with the file): `[Convert]::ToBase64String([IO.File]::ReadAllBytes("fission180-debug.keystore")) | Set-Clipboard`,
  then paste.
- `FISSION180_ANDROID_KEYSTORE_PASS`: the one line inside `fission180-debug.pass`.

## The home server (for the Master Control session)

The runner `grid-server` (Docker, Ubuntu 22.04, user uid 2401 without sudo, 8 threads, 18 GB; see
`docs/fission180/self-hosted-runner.md`) builds the Linux half of every build today. For the APK the
same runner needs, under the owner's rule (only `workflow_dispatch` and `fission180-v*` tag jobs; never
a pull request):

1. **A persistent folder for the Android build**, about 40 GB, owned by uid 2401, mounted at
   `/android-cache` (the toolchain, Qt and PySide for Android, the libraries built for Android, the
   FreeCAD Android build tree; kept between builds like `/ccache`, so a build only compiles what
   changed: 2026-12-17 one changed C++ file rebuilt in minutes). The job sets
   `F180_ANDROID=/android-cache` (`tools/fission180/android/deps/common.sh`).
2. **In the image** (what this sandbox has and the scripts use): `openjdk-17-jdk-headless` (or 21:
   `java`, `keytool`; Gradle for Qt's packaging), `python3.11` (+ `python3.11-venv`; the .pyc files
   and FreeCAD's code generators must be 3.11), `cmake` 3.28 or newer, `ninja-build`, `qemu-user`
   (`qemu-aarch64`, for the APK's checks under emulation), `zip`, `unzip`, `xz-utils`, `patch`,
   `pkg-config`, `autoconf`, `make`, `gcc`/`g++`, `perl`, `git`, `curl`, `file`; and for the
   build-machine Python 3.11.14 that deps/python compiles first (it must import zlib and ssl:
   the server's first build stopped there, 2026-12-17): `zlib1g-dev`, `libssl-dev`, `libffi-dev`,
   `libbz2-dev`, `liblzma-dev`, `libsqlite3-dev`, plus `automake`, `libtool`, `m4`.
3. **Network:** `dl.google.com` (Android's NDK and SDK), `download.qt.io` (Qt for Android, PySide6's
   Android wheels), `github.com` and `conda.anaconda.org` (sources, SWIG): the runner already has the
   open internet.
4. **First build:** the job runs `tools/fission180/android/get_android_sdk.sh`, the `deps/*/build.sh`
   scripts, `freecad/build.sh` and `app/build_apk.sh fission`; the first one builds every Android
   library (several hours on 8 threads), later ones only what changed.

## For Claude

- Rebuild by hand (while a session still has the toolchain): `docs/fission180/quest-native/fission-apk.md`
  section 3. Build from the release's commit (`git checkout --detach <commit>`): `build_apk.sh`
  refuses an install whose Fission files are older than the source.
- Name in a release: `Fission180_v<version>-Android-arm64.apk` (`make_release_files.classify`: a
  `Fission180*.apk` is role `apk`; installed updaters read only the roles they know, so the new role
  is safe for every Fission 180 out there: test_make_release_files).
- The update check on Android: `quest_shell._android_updates` wraps `update_ui._start_if_due`,
  `start_check` and `install_now` (Quest and phone); the PC's check never runs there. The address
  handed to the browser must be the asset's `browser_download_url` (https); Quest mode intercepts
  only folder opens (`_show_in_folder`, `_open_folder`, `open_location`), never `openUrl` itself.
