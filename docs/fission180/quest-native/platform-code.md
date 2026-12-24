# Fission 180's operating-system and desktop code on the Quest (W6 audit, key `platform-code`)

Wave-1 report, 2026-12-14, branch `experimental-vr`. Nothing in Fission or FreeCAD was changed. Scratch files
(downloads, probes, benchmarks): `.fission180-cache/quest-native/platform-code/`. Measurements ran in the sandbox
(4 shared x86_64 cores, no GPU), never on a Quest; Quest behaviour that was not checked is marked **guess**.

## What this means for the Quest (plain words)

- **Most of Fission's "talk to the computer" code will not crash on the Quest; it will quietly do the wrong
  thing.** The Python we plan to ship (Chaquopy's Python 3.11) tells programs it is running on "linux". So
  every place where Fission says "on Linux, do X" will try the Linux way: look for Linux programs, Linux
  folders, the Linux key ring. None of those exist on the Quest, so the feature falls back or goes silent.
  Wave 2 needs one switch, "is this Android?", checked before every Linux branch (section 1).
- **Where your designs live needs a decision.** Left alone, the Quest version would keep designs in a folder
  that Android **deletes when the app is uninstalled** (and reinstalling with a different signing key forces an
  uninstall). The safe answers are your NAS, or a folder in the Quest's shared storage after you allow "access
  to all files" once (section 2).
- **The NAS needs a small network-share client inside Fission.** Android apps cannot mount a network share
  the way your PC or laptop does. I measured three options against a test share in the sandbox. The plain-Python
  one (`pysmb`) was the lightest and fastest here; it only speaks the older SMB2 protocol, so it depends on your
  NAS settings (question for you in section 8). Fission would copy a design to the headset when you open it and
  send it back when you save (section 4.2).
- **AI keys go into Android's key safe (the Keystore).** It works like Windows' DPAPI that Fission already
  uses: the key is locked by a key that never leaves the headset, so a copied file is useless on another
  device (section 4.3). *(Verification: Android says Keystore keys "can be bound to the secure hardware ...
  When this feature is enabled"; whether the Quest 3's are hardware-backed was not checked.)*
- **Internet (updates, AI) needs one extra step**: the Python we ship does not know where Android keeps its
  list of trusted certificate authorities, so every secure connection would fail until Fission hands it that
  list at start (section 4.4). Same for log lines: they must be sent to Android's log, or nobody can read them.
- **Updates**: small Python-only fixes can be downloaded and switched in by Fission itself (no new APK, about
  5-11 MB). Bigger updates are a new APK. Android 14 even describes a way for an app to update itself without a
  confirmation click; whether the Quest allows it has to be tried on the headset (section 4.5). One rule is
  absolute: **every APK must be signed with the same key forever**, or updating is impossible.
- **Not on the Quest at first** (section 5): simulation, manufacture (toolpaths), sending to a slicer, MP4 video
  export, git version history, "let AI apps control Fission", local AI models on "this computer", opening files
  or folders in other apps, and web pages without leaving VR.
- **Efficiency findings from this audit** (section 6): Fission builds a fresh secure-connection setup for every
  AI request (5.2-5.5 ms of CPU and 0.79 MB each, measured); one shared setup removes that. Sounds should use
  Android's own sound player rather than loading Qt Multimedia (3.1 MB of libraries for 82 KB of sounds).

---

## 0. How this was checked

| What | How |
|-|-|
| Every OS / desktop dependency in `src/Mod/Fission180/fission180`, `Init.py`, `InitGui.py` | `grep` over the 709 program files (*verification: 713 now; `vr_windows.py`, `vr_keyboard.py`, `quest_mode_core.py`, `quest_mode.py` were added after this report and use no OS call beyond `sys.getandroidapilevel`*) for `subprocess`, `QProcess`, `os.system`, `os.startfile`, `webbrowser`, `QDesktopServices`, `ctypes`, `winreg`, `sys.platform`, `os.name`, `platform.*`, `expanduser`, `APPDATA`, `XDG_*`, `QStandardPaths`, `tempfile`, `QFileDialog`, `clipboard`, `urllib`, `ssl`, `socket`, `http.*`, `threading`, `multiprocessing`, `signal`, `faulthandler`, `keyring`, fonts, sounds; then every hit read in context |
| What Python reports on the Quest | Chaquopy 3.11.14-0 target (fetched by the `dependencies` agent) and its `stdlib-pyc` zip (downloaded here: Maven Central, 4,819,241 bytes, sha256 `f073506702d3ab29130444a8c3be8b43476d8d4cb718de9a579c7287f164d697`), read with `unzip -l`, `strings`, `nm -D`, `readelf -d` |
| What Fission decides on the Quest today | `probe/android_like_probe.py`: Fission's pure modules run with FreeCAD 1.1.4's own Python 3.11.14, `env -i HOME=<files> TMPDIR=<cache> PATH=<empty dir>`, `-I -S` (no keyring module, no desktop programs) |
| Android behaviour | Android developer documentation pages, fetched (list in section 9); Qt 6.8.3 sources (`qt/qtbase` tag `v6.8.3` on GitHub); bionic (`aosp-mirror/platform_bionic` `main`); Chaquopy runtime (`chaquo/chaquopy` `master`); pyjnius 1.9.0 |
| SMB clients | Samba 4.19.5 on `127.0.0.1:4450` in the sandbox, a 32 MiB file, pysmb 1.2.15 and smbprotocol 1.17.0 in a Python 3.13.18 venv, 3 runs each (`bench/smb_bench2.py`, `bench/smb_bench_python.txt`). libsmb2 could not be fetched (GitHub archive and codeload refused by the session's network: HTTP 403) so it is **not measured** |
| TLS setup cost | `bench/ssl_ctx_bench.py`, FreeCAD's Python 3.11.14 / OpenSSL 3.6.0, Ubuntu's CA bundle (120 certificates, 182,023 bytes), 5 samples of 200 |

Blocked hosts (curl `CONNECT tunnel failed, response 403`): `source.android.com`, `httptoolkit.com`,
`codeload.github.com` (for libsmb2), `api.github.com` for repositories outside this session.

---

## 1. The fact that decides most rows: Python on the Quest says "linux"

| Fact | Evidence |
|-|-|
| Chaquopy's Python 3.11.14 reports `sys.platform == "linux"` | its stdlib holds `_sysconfigdata__linux_.pyc` (`unzip -l target-3.11.14-0-stdlib-pyc.zip`); the name is `_sysconfigdata_{abiflags}_{sys.platform}_{multiarch}` (`usr/lib/python3.11/sysconfig.py:456-461` in FreeCAD's AppImage) |
| `sys.platform == "android"` only exists from Python 3.13 | PEP 738, cited in `docs/fission180/quest-native/dependencies.md:61` (*verification: line moved from :51 after that report was edited*); `strings` of Chaquopy's `libpython3.11.so` holds `linux` and no `android` |
| The reliable Android test on 3.11 is `hasattr(sys, "getandroidapilevel")` | `strings libpython3.11.so` (Chaquopy) contains `getandroidapilevel($module, /)`; Python 3.11's own stdlib uses exactly this test: `subprocess.py:1815` (shell `/system/bin/sh`), `locale.py:654`, `multiprocessing/util.py:111` |
| `os.name` is `"posix"`, so every `os.name != "nt"` branch also runs | probe output (`probe/android_like_probe.out`) |

What Fission's own code decides today in an Android-like process (probe, FreeCAD's Python 3.11.14):

| Module | Decision | Meaning on the Quest |
|-|-|-|
| `secrets_store.Store` | backend `"file"`, warning "not encrypted" | AI keys in a plain JSON file (section 4.3) |
| `update_core.detect_layout` | `{"os": "linux", "kind": "linux"}` | |
| `update_core.plan` | kind `"browser"` | "Update now" only opens the release page in a browser |
| `neon_sound._linux_backend` | `None` | silent (no `pw-play` / `paplay` / `aplay`) |
| `shutil.which` for `git`, `ffmpeg`, `sh` | `None`, `None`, `None` | no git versions, no MP4 (the Quest's `/system/bin` has `sh`, the probe's empty PATH did not; **guess** for the rest) |
| `fonts.system_dirs` | only folders that exist; on Android `/usr/share/fonts` etc. do not (the probe listed the sandbox's own) | sketch text offers only FreeCAD's bundled fonts |

**Recommendation (wave 2, desktop-safe):** one helper, e.g. `fission180/platform_core.py: is_android()`
returning `hasattr(sys, "getandroidapilevel")` (true on 3.11 Chaquopy and on 3.13+), checked **before** every
`sys.platform.startswith("linux")` / `os.name` branch listed below. On the desktop it is always false, so the
desktop behaviour cannot change. *(Verification: since this report, `quest_mode_core.android_api_level()` and
`mode()` (`quest_mode_core.py:49-58, 62`) do exactly this test, with a test switch; wave 2 should reuse them
instead of adding a second helper.)*

---

## 2. Where files go on the Quest

### 2.1 What the system gives

| Thing | On the Quest | Evidence |
|-|-|-|
| `HOME`, so `os.path.expanduser("~")` | the app's private files folder (typically `/data/user/0/<package>/files`; not listed on a Quest) | Qt's loader: `setEnvironmentVariable("HOME", context.getFilesDir()...)` (`qtbase v6.8.3 src/android/jar/src/org/qtproject/qt/android/QtLoader.java:110`), through `android.system.Os.setenv` (`:248-252`) |
| `TMPDIR`, so `tempfile.gettempdir()` | the app's cache folder | `QtLoader.java:111`; probe: `gettempdir` = the `TMPDIR` given |
| FreeCAD's user home (`getpwuid` of the app's user) | `"/data"` (not writable) | `src/App/ApplicationDirectories.cpp:351-369` uses `getpwuid_r` when `FC_OS_LINUX` (defined for any `__linux__`, `src/FCConfig.h:60-62`); bionic gives app users `pw_dir = "/data"` (`libc/bionic/grp_pwd.cpp:507-515`) |
| FreeCAD's user data (`App.getUserAppDataDir()`) | `QStandardPaths::GenericDataLocation` = `getExternalFilesDir()` = `/storage/emulated/0/Android/data/<package>/files/Fission180/...` | `ApplicationDirectories.cpp:468-478`; `qstandardpaths_android.cpp:200-203` (SDK >= 30) |
| FreeCAD's user config (`user.cfg`) | `getFilesDir()/settings` (private) | `qstandardpaths_android.cpp:193-196` |
| `QStandardPaths.DocumentsLocation` / `DownloadLocation` | `getExternalFilesDir("Documents" / "Download")`, app-specific | `qstandardpaths_android.cpp:173-178, 189-192` |
| `DesktopLocation` | `getFilesDir()` (private, invisible to the user) | `qstandardpaths_android.cpp:213-215` |
| App-specific storage is **deleted on uninstall** | "When the user uninstalls your app, the files saved in app-specific storage are removed" | developer.android.com/training/data-storage/app-specific |
| FreeCAD's program folder (`App.getHomePath()`) | from `readlink("/proc/self/exe")`, which in an Android app is the system's app starter, so roughly `/system/` (**guess**: not checked on a Quest). *Verification: when Python is already running, it is `realpath(argv[0])` instead, and the app shell sets `argv[0]` (`app-shell.md:204`)* | *corrected by verification:* `src/App/ApplicationDirectories.cpp:703-752` (called from `Application.cpp:2498`); `Application.cpp:3384-3432` is an older copy that nothing calls any more |
| Overrides FreeCAD already reads | `FREECAD_USER_HOME` (home, data and config), `FREECAD_USER_DATA`, `FREECAD_USER_TEMP`. *Verification: each is used only if that folder already exists; otherwise FreeCAD drops it without a word (`toNativePath` clears it, `ApplicationDirectories.cpp:434-442`)* | `ApplicationDirectories.cpp:427-466`, used for home `:220-222`, data `:241`, config `:250`, cache `:260` |

### 2.2 Recommendation

- The app shell (W4) sets `FREECAD_USER_HOME=<filesDir>/fission` and `FREECAD_USER_TEMP=<cacheDir>` before
  FreeCAD starts, **and creates both folders first** (a missing folder makes FreeCAD ignore the variable and fall
  back to `/data`, see 2.1). Then settings, secrets, recovery copies, the AI bridge file and caches are private
  to the app, and FreeCAD's "/data" home is never used.
- Crash logs and "Report a Problem" files go to the app-specific **external** folder instead (so a Claude session
  on Luca's PC can `adb pull` them; whether `adb` can read `Android/data/<package>` on Horizon OS: **guess**, to
  try).
- **Project folder:** today `versions_ui.default_project_folder()` (`versions_ui.py:130-135`) gives
  `DocumentsLocation/Fission 180 Designs`, which on the Quest is app-specific and deleted on uninstall.
  Options: (a) the NAS (section 4.2); (b) `/sdcard/Fission 180 Designs` with `MANAGE_EXTERNAL_STORAGE`
  ("Allow access to manage all files", asked once through `ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION`; grants
  direct path access to shared storage, which FreeCAD's C++ needs: developer.android.com/training/data-storage/manage-all-files).
  Whether Horizon OS shows that settings page: **guess** (developer builds can also grant it over adb; not
  checked). Never the app-specific folder without a warning.
- `report_ui.default_save_path()` (`report_ui.py:230-239`) saves to `DesktopLocation`, which on Android is the
  private files folder: the person could never find the file. Use the external app folder or Download.

---

## 3. Every OS / desktop dependency, with what happens on the Quest

Counts (grep, section 0): `subprocess` imported in 9 files, 8 of which start programs (`ai/installers.py`
only formats a command line, `ai/installers.py:338-343`); `QProcess.startDetached` in 2 more files;
`QDesktopServices.openUrl` at 12 call sites in 12 files (8 local files or folders, 4 web addresses); `ctypes`
in 6 files; `sys.platform` / `os.name` / `platform.*` branches in 23 files (*verification recount: 22 files
name `sys.platform` / `os.name` / `platform.<fn>()`; 24 counting `update_core.py` and `touchpad_core.py`, which
branch on a platform string passed in*); `QFileDialog` at 27 call sites in 18 files (*corrected by verification:
was "20 files"; `grep -rn 'QFileDialog\.get'` gives 27 lines in 18 files*); clipboard `setText` at 8 call sites in 7 files; 13 `threading.Thread(` sites plus one
`ThreadingHTTPServer`. **None** of: `multiprocessing`, `concurrent.futures`, `os.startfile`, `webbrowser`,
`os.system`, `os.popen`, `os.fork`, `keyring` as a hard dependency, `requests`, `certifi`, `sqlite3`, `dbus`.

### 3.1 Programs Fission starts (child processes)

Android rule: an app may `fork`/`exec`, but "Untrusted apps that target Android 10 cannot invoke execve()
directly on files within the app's home directory ... Apps should load only the binary code that's embedded
within an app's APK file" (developer.android.com/about/versions/10/behavior-changes-10). So a helper program
must be shipped inside the APK as `lib<name>.so` in the native-library folder, with native libraries extracted
to disk (`android:extractNativeLibs` / `useLegacyPackaging`; with it off, libraries stay inside the APK and
there is no file to run: developer.android.com/guide/topics/manifest/application-element).

| Where | What it does | On the Quest | Replacement |
|-|-|-|-|
| `pattern_progress.py:36-49, 109-140` | heavy pattern booleans in a separate `FreeCADCmd` (`pattern_worker.py`) so the window lives, Cancel works and memory goes back (docstring: the knurl took 830 MB, `:4-6`) | no `FreeCADCmd` found, `build_outside` returns `None` and the build runs **in Fission's process** (`:14-15`): the VR world freezes for the whole build | first: the XR frame thread with a "working" sign (`qt-on-quest.md:31-40`, *lines moved since this report*); later, if needed, a `FreeCADCmd` built as `libfreecadcmd.so` or an Android `:worker` process (`<service android:process=...>`: developer.android.com/guide/topics/manifest/service-element). *Corrected by verification:* the text said "each extra FreeCAD process costs hundreds of MB" from the 447 MB of the whole GUI Fission (`freecad-modules.md:18`). A headless `freecadcmd` with `Part` loaded measured **70-72 MB** RSS (`VmHWM`, AppImage 1.1.4, sandbox x86_64, 3 runs); the job's own memory (the knurl's 830 MB) comes on top, but it would be spent in-process too, and a worker gives it back when it ends. An Android `:worker` service process also carries the Java runtime (not measured) |
| `simulation.py:2762-2786` (`ccx`, `gmsh`), `:2789-2806` (`FreeCADCmd` for Netgen), `:3618-3650` (`Popen` on a thread), `:3806-3810` | the FEM solver and meshers | programs absent; FEM modules are left out at first (`freecad-modules.md:11-12`) | not at first (section 5) |
| `manufacture.py:1328-1343, 1430-1450` | the CAM engine in `FreeCADCmd` | absent; "could not find its command-line program" | not at first |
| `animation_video.py:53-73, 288-300` | `ffmpeg` makes the MP4 | `ffmpeg()` returns `None` | PNG frames work; MP4 later through Android's encoder (MediaCodec) via JNI or an `ffmpeg` shipped as `libffmpeg.so` (**not checked**) |
| `versions.py:562-599` | `git` for design versions in the project folder | `shutil.which("git")` = `None` (probe) so the plain store (`<Design>.versions/`) is used | section 4.2.4 |
| `neon_sound.py:131-138, 309-327` | Linux sound players `pw-play` / `paplay` / `aplay` | none found, silent | section 4.7 |
| `update_ui.py:753-776`, `update_core.py:562-602` | the helper that finishes an update after Fission quits (PowerShell on Windows, `/bin/sh` for the AppImage) | never reached (plan is "browser") | section 4.5 |
| `secrets_store.py:245-277` | macOS `security` command | never chosen (only `darwin`) | none needed |
| `export_ui.py:40-48, 601-650, 885` | `QProcess.startDetached` of a slicer found on the computer | no slicers; `found_slicers` finds none | not at first (export the file instead) |
| `scripts_ui.py:222-246` | "Edit" a script in an external editor | no editor; falls back to FreeCAD's own editor (`:240-245`) | none needed |
| `ai/actions/make_actions.py:173` | AI "send to slicer" | as `export_ui` | not at first |

### 3.2 Opening web pages, files and folders in other programs

Qt on Android: web addresses go to an Android `ACTION_VIEW` intent; `file://` addresses only work through a
`FileProvider` declared in the manifest, else `openUrl` returns false and Qt warns "No file provider found"
(`qtbase v6.8.3 src/plugins/platforms/android/qandroidplatformservices.cpp:50-66, 85-92, 147`). *Verification:
even with a FileProvider, Qt 6.8.3 only uses it as a check: `openUrlWithAuthority` makes the `content://`
address, then opens the original `file://` address (`:115-120`; `QtNative.openURL` passes non-`content` addresses
through unchanged, `QtNative.java:136-140, 167-187`). Android throws `FileUriExposedException` when an app
targeting Android 7+ "exposes a file:// Uri to another app" (developer.android.com/reference/android/os/FileUriExposedException);
Qt catches it and returns false. Qt's `dev` branch now opens the `content://` address
(`raw.githubusercontent.com/qt/qtbase/dev/.../qandroidplatformservices.cpp:115-129`, read 2026-12-14). So with Qt
6.8.3, opening a local file needs Fission's own native helper (4.1) in any case; behaviour on a Quest not tried.*
A folder cannot be shared through a FileProvider (only files: `openUrlWithAuthority` builds a `File`, `:111-121`)
*(unverified: a `java.io.File` can name a folder, so the cited code does not prove this; that no Quest app opens a
folder address is a guess)*. Opening another app (the Quest Browser) from an immersive app very likely leaves VR
(**guess**, to try).

| Where | Opens | On the Quest | Replacement |
|-|-|-|-|
| `update_ui.py:244-251` | release notes / page | browser, leaves VR (guess) | show notes in a VR panel (Fission already has the text in the release JSON); browser only on request |
| `home_notices_ui.py:208-211`, `report_ui.py:242-246` | web pages (report, notices) | as above | same |
| `hardware_catalog_ui.py:57-64` | a supplier's catalogue page | as above | keep, with "opens the browser, leaves VR" |
| `home_ui.py:1377-1381`, `versions_ui.py:2421-2423`, `scripts_ui.py:249-258`, `export_ui.py:29-37` | a **folder** in the file manager | fails (no FileProvider for folders) | hide on Android |
| `drawing_ui.py:34`, `simulation_results_panels.py:2689-2691` (HTML in `gettempdir()`, `:2633`), `manufacture_post_ui.py:53-60`, `ai_ui.py:160-163` | an exported **file** (PDF, HTML, G-code, handbook) | needs a FileProvider and an app that takes the type; leaves VR | Android "share" intent through a FileProvider (Fission's own native helper, section 4.1); PDF / HTML preview in a VR panel later |

### 3.3 `ctypes` (Windows DLLs, mangled names, libc)

| Where | What | On the Quest | Replacement |
|-|-|-|-|
| `titlebar_win.py:54-55` (+ `:66-138` inside functions) | Windows title bar | `available()` is false, inert | skip `titlebar_ui` entirely on Android (no window is ever shown: `qt-on-quest.md:13-17`) |
| `secrets_store.py:23, 125-205` | DPAPI through `crypt32` | not chosen; the module-level `import ctypes` and `DATA_BLOB(ctypes.Structure)` need `_ctypes`, which Chaquopy ships (`lib-dynload/_ctypes.cpython-311.so`, no libffi dependency: `readelf -d`) | Keystore backend with the same shape (4.3) |
| `locations_ui.py:119-128` (`GetDriveTypeW`), `:239-271, 297-306` (`winreg`) | network drive test, OneDrive / Google Drive from the registry | only under `os.name == "nt"`, inert | none |
| `crashlog_core.py:85-127`, `ai/bridge_core.py:360-410` | "is that process alive" (`OpenProcess` on Windows, `os.kill(pid, 0)` elsewhere) | `os.kill` path; works for own processes | none (but see 4.8 for the crash marker) |
| `vr_scene.py:90-136` | finds FreeCAD's `So3DAnnotation::render` flag by mangled name (`_ZN3Gui14So3DAnnotation6renderE`) in `ctypes.CDLL(None)` or `libFreeCADGui.so` | `CDLL(None)` (the process' global scope) does not see libraries Android loaded for the app: pyjnius' maintainers found `dlsym(RTLD_DEFAULT, ...)` "returns NULL even though libSDL2.so is loaded" and had to `dlopen` by name (`kivy/pyjnius 1.9.0 jnius/jnius_jvm_android.pxi:20-27`). The by-name fallback works only if FreeCAD's Gui stays a separate `libFreeCADGui.so` with the symbol exported (**guess**); if the build merges libraries, the on-top layer silently stays out of VR | read and set the flag from C++ (Fission180XR or a `FISSION180:` Python binding in FreeCADGui) instead of a symbol lookup |

### 3.4 `sys.platform` / `os.name` branches (the ones not covered above)

| Where | On the Quest (Linux branch runs) | Action |
|-|-|-|
| `neon_popups.py:30-52` `compositing()` | no `DISPLAY`/`WAYLAND_DISPLAY`/`XDG_CURRENT_DESKTOP`, so `False` (solid pop-ups) | Android: decide explicitly (panels are grabbed into VR, so see-through may be fine; W5) |
| `touchpad_ui.py:173` | touchpad pan direction | no touchpad on the Quest; skip the module |
| `report_ui.py:131-137`, `neon_selfcheck.py:241` | `platform.platform()` gives a Linux kernel string | report "Android 14, Quest 3" from `android.os.Build` (4.1) |
| `slicer_core.py:89-96`, `export_ui.py:596, 611, 641` | looks for Linux slicers | hide 3D Print's "send to slicer" |
| `ai/installers.py:72-90`, `ai/fission180_mcp.py:118-142`, `ai_ui.py:35-50` | writes Claude Desktop / Gemini CLI settings under `~/.config` (the app's private folder), finds no `python3` | hide "Add an AI" (no such apps on the headset) |
| `locations_ui.py:281-316`, `locations_core.py:379-470` | looks for Dropbox / OneDrive / Google Drive folders under `HOME` | finds none; hide the cloud offers, keep NAS |
| `fonts.py:470-497` | XDG and `/usr/share/fonts` | add `/system/fonts` on Android (4.7) |
| `update_core.py:340-371`, `update_ui.py:156-162` | `"linux"` layout | section 4.5 |
| `secrets_store.py:406-425` | file backend | section 4.3 |
| `crashlog_core.py:98`, `simulation.py:2765, 2797, 3808`, `pattern_progress.py:42`, `manufacture.py:1334`, `bridge_core.py:173, 371`, `installers.py:145` | `.exe` suffix, `chmod`, process checks | harmless |
| `interface_scale.py:41-69` (`Init.py:17`) | sets `QT_SCALE_FACTOR` in the environment before Qt starts | works the same; the VR panels decide the size anyway (W5) |

### 3.5 Secrets (`secrets_store`)

`secrets_store.py:2-17, 406-425`: Windows DPAPI, macOS Keychain, Linux `keyring` / `secretstorage`, else a
private plain file (`0600`, `:72-95`). On the Quest: `keyring` and `secretstorage` are not shipped and there is
no D-Bus Secret Service, so the **plain file** is chosen and the settings show "not encrypted" (probe). With
section 2.2's private folder it is readable only by the app's own Linux user (Android's per-app sandbox), but it
is unencrypted and Android backs up app files by default (`android:allowBackup` "The default value of this
attribute is true": application-element page). Replacement: section 4.3.

### 3.6 Places, NAS and the project folder

`locations_ui.py` treats every place as **a folder path**: a mounted share (`/proc/self/mountinfo`, `:104-116`;
network types `locations_core.py:197-203`), a UNC path (`locations_core.py:237-240`) or a Windows drive
(`:119-128`). Files are opened by path, including by FreeCAD's C++. On the Quest no NAS path exists: apps
cannot mount shares and Android has no built-in SMB access for apps (`quest-native-study.md` section 4.6;
mounting needs root: **guess**). Also:

- `computer()` uses `socket.gethostname()` (`locations_ui.py:80-83`), likely "localhost" on Android (**guess**), and
  `user()` / `versions._user()` / `drawing.py` / `report_ui.py:52-54` use `getpass.getuser()`, which on Android
  is the app's Linux user name such as `u0_a123` (bionic `grp_pwd.cpp:495-517`) *(verification: only when no
  `LOGNAME` / `USER` / `LNAME` / `USERNAME` variable is set, which `getpass.py:162` reads first; unverified on a
  Quest)*. Lock notes on the NAS would read
  "u0_a123 on localhost". Use the device model (`Build.MODEL`) plus a "name of this device" setting.
- The reachability looks (`folder_status`, `locations_ui.py:207-225`) already run on worker threads; with SMB
  they must reuse one connection (section 6).

### 3.7 Updates and installers

`update_core.py` + `update_ui.py`: daily check of GitHub releases on a worker thread (`update_ui.py:367-394`),
SHA-256-checked download, then a "module" (Windows quick update through PowerShell), an "installer" (Windows) or
an "appimage" (Linux) hand-over (`update_core.py:374-449`). On the Quest every path ends in "browser"
(`update_core.py:405-408`, probe). The program installers (Windows installer, AppImage) do not exist on the
Quest; the APK replaces them. Section 4.5.

### 3.8 File dialogs

27 `QFileDialog` calls (list: `grep -n QFileDialog` in section 0). With native dialogs, Qt for Android opens the
system picker (`ACTION_OPEN_DOCUMENT`, `ACTION_CREATE_DOCUMENT`, `ACTION_OPEN_DOCUMENT_TREE`:
`qandroidplatformfiledialoghelper.cpp:182-216`), a 2D Android window outside VR that returns `content://`
addresses, which FreeCAD's C++ cannot open by path. Fission already switches native dialogs off **while VR runs**
(`vr_panels.py:925-950`) and gives the setting back afterwards (`:952-970`). On the Quest VR is always on:
switch them off at start and never give them back. Qt's own dialog then lists real folders, so it only sees what
the app may read by path (section 2.2). The VR-panel side of dialogs is W5's (`vr-only-gaps.md`).

### 3.9 Fonts

Sketch text (`text.py:110-128`, scanned once per session, cached by `fonts.scan`) reads font files from
`fonts.system_dirs()` (`fonts.py:470-497`): Windows folders, or XDG / `/usr/share/fonts`. Android keeps its fonts
in `/system/fonts` (Qt's own fallback: `qstandardpaths_android.cpp:265`). Add `/system/fonts` on Android; the
scan is lazy and cached already. The Neon UI fonts (`neon_style.py:13-18, 40-55`) are Fission's own files
registered with Qt and need nothing.

### 3.10 Sounds (`neon_sound`)

Order: Qt Multimedia, `winsound`, Linux players, silence (`neon_sound.py:9-16, 106-140`). Sounds are **off by
default** (`:6`). On the Quest: Qt Multimedia exists only if the APK ships it (PySide6's Android wheel has
`QtMultimedia.abi3.so` 794,664 bytes, `libQt6Multimedia_arm64-v8a.so` 1,117,472, the Android media plugin
538,136 and the FFmpeg media plugin 635,552: 3,085,824 bytes, `unzip -l`); otherwise silent. The five sounds are
81,582 bytes in all (mono, 22,050 Hz, 16-bit; `ls -l`, `wave`). Section 4.7. *Verification, two more costs of
Qt Multimedia: (1) the FFmpeg plugin needs `libavformat`, `libavcodec`, `libswresample`, `libswscale` and
`libavutil` (`readelf -d` NEEDED), which the wheel does not contain, so the 3.1 MB is not the whole bill;
(2) the module's Android dependency file asks for the `CAMERA`, `RECORD_AUDIO`, `BLUETOOTH` and
`MODIFY_AUDIO_SETTINGS` permissions (`PySide6/Qt/lib/Qt6Multimedia_arm64-v8a-android-dependencies.xml`), which
Qt's deployment tool would put in the manifest unless removed. Both favour the SoundPool route.*

### 3.11 Clipboard

8 calls, all `QApplication.clipboard().setText(...)` (copy a report, a value, an error). Qt for Android writes
through Android's `ClipboardManager` (`QtClipboardManager.java:34-40`). Writing works; Android only limits
**reading** to the focused app (`ClipboardManager.getPrimaryClip`: "If the application is not the default IME or
does not have input focus this return null"). Fission never reads it. No change needed; on a headset the copied
text is only useful for pasting into another Quest app.

### 3.12 Network, TLS and certificates

| Where | What | On the Quest |
|-|-|-|
| `update_core.py:110-158` | `urllib.request.urlopen` to `api.github.com` / `github.com` | needs `INTERNET` permission ("Allows applications to open network sockets": `Manifest.permission`) and CA certificates (4.4) |
| `ai/providers/_common.py:66-72, 87-125`, `_stream.py:148` | Anthropic, OpenAI, Gemini over HTTPS; a new `ssl.create_default_context()` for **every** request | CA certificates (4.4); per-request cost (section 6) |
| `ai/providers/openai_compat.py:35-36`, `ai/chat_ui.py:93` | Ollama / LM Studio at `localhost` | `localhost` is the headset, not the PC: the address must be the PC's LAN address. Cleartext HTTP from Python is not blocked by Android's cleartext setting, which "platform components" enforce and third-party libraries are only "encouraged to honor" (application-element page, `usesCleartextTraffic`) (my reading; not tried) |
| `ai/bridge.py:344-379`, `ai/fission180_mcp.py` | 127.0.0.1 server for AI apps (off by default: `bridge.py:68-69`) | no AI apps on the headset; leave off / hide |
| `urllib` proxies | on Linux-like systems urllib reads proxies **only from environment variables** (`urllib/request.py:2781-2783`) | an Android Wi-Fi proxy is ignored (rarely matters) |

Chaquopy's OpenSSL is 3.0.18 with `OPENSSLDIR "/usr/local/ssl"` (`strings libcrypto_python.so`), a folder Android
does not have (Android has no `/usr`: **guess**, not listed on a Quest). Chaquopy's own runtime therefore replaces
`ssl.SSLContext.set_default_verify_paths` with its bundled `cacert.pem` (`chaquo/chaquopy
product/runtime/src/main/python/java/android/__init__.py:101-115`), noting that OpenSSL ignores `SSL_CERT_FILE`
"when getauxval(AT_SECURE) is enabled, which is always the case on Android" (`:106-110`). *Verification: the
same comment goes on (`:109-110`): "TODO: ... we have now patched our OpenSSL build to ignore AT_SECURE, so we
can probably use the environment variable now". So `SSL_CERT_FILE` may work with Chaquopy's OpenSSL (unverified);
the plan below (Android's own CAs, one shared context) does not depend on it.* We use Chaquopy's
Python **without** its runtime (`qt-on-quest.md` section 7, ":497 borrow the mechanisms, not the tool";
`dependencies.md` 1.1), so we must do this ourselves.

### 3.13 Threads, processes and signals

- 13 `threading.Thread` sites (update check / download / tidy, NAS looks, Home's worker, AI chat and model list,
  MCP calls, simulation stages) and one `ThreadingHTTPServer` (AI bridge). Plain pthreads: they work on Android.
  Threads that call Java must be attached to the Java VM; Qt's `QJniEnvironment` does that by itself
  (`qjnienvironment.cpp:64-80`).
- `multiprocessing` is not used. Keep it that way: its locks need `sem_open`, which Android lacks, and
  `/dev/shm` does not exist (Chaquopy runtime `__init__.py`, `initialize_multiprocessing`, comments "don't work on
  Android", "/dev/shm, which doesn't exist on Android"); Chaquopy's lib-dynload has no `_posixshmem`
  (`unzip -l`).
- `signal.signal(SIGPIPE, SIG_IGN)` (`update_ui.py:276-288`, `bridge.py:344-355`) must run on Python's main
  thread; on Android that is the Qt thread that started Python (`qt-on-quest.md:121-122`, *line moved from :115
  since this report*). Fine as is.
- When the headset is taken off, Qt pauses its event loops (`QT_BLOCK_EVENT_LOOPS_WHEN_SUSPENDED`,
  `QtLoader.java:112`), so Fission's timers stop; worker threads (a download) keep running. Acceptable.
  *(Verification: only by default; the manifest entry `android.app.background_running = true` sets it to "0"
  and keeps the loops running, `QtLoader.java:117-122`.)*

### 3.14 Crash reporter and logs

`crashlog.py:48-80`: Python `faulthandler` into `<user data>/Fission180/crash/`, chained `excepthook`s, a
"session running" marker removed at a clean exit (`atexit`, `:76`); the next start says "closed unexpectedly"
(`crashlog_core.stale_sessions`). On the Quest:

- Android ends apps without a clean exit as a matter of course (`ApplicationExitInfo` reasons include
  `REASON_LOW_MEMORY`, `REASON_USER_REQUESTED`, `REASON_SIGNALED` "for example, OsConstants.SIGKILL",
  `REASON_PACKAGE_UPDATED`: developer.android.com/reference/android/app/ApplicationExitInfo). Every such end
  would show "closed unexpectedly". Replacement: at start, read the last exit reason
  (`ActivityManager.getHistoricalProcessExitReasons`, API 30) and only say "closed unexpectedly" for crashes;
  for native crashes, "Beginning with API 31, tombstone traces will be returned for REASON_CRASH_NATIVE" (same
  page), so the crash log can include the native stack too.
- `faulthandler` and Android's own crash handling both install signal handlers. Whether Python's handler still
  writes its file under Android's runtime: **guess**, test on the headset with a deliberate crash.
- Fission's log lines go to FreeCAD's console (`fission180/__init__.py:134-149`) and some to `stderr`
  (`secrets_store.py:47-48`). On Android nobody sees `stdout`/`stderr` unless they are sent to logcat: Chaquopy's
  runtime does that for Python < 3.13 with `__android_log_write` (`__init__.py:16-22`, "this was upstreamed in
  Python 3.13"). The app shell must route Python's streams and FreeCAD's console to logcat (tag
  `Fission180`), so `adb logcat` shows every `[Fission 180]` line.

### 3.15 py-spy and diagnostics

py-spy is a developer tool in `docs/fission180/dev/lessons.md:119-122`, not program code (`grep` finds none in
`src/Mod/Fission180`). On the Quest: `faulthandler.register(signal.SIGUSR1, all_threads=True)` into the crash
folder gives "dump every Python stack now" (`adb shell run-as <package> kill -USR1 <pid>` for a debuggable build:
**guess**, to try), and the NDK's `simpleperf` profiles native code (present:
`.fission180-cache/android/sdk/ndk/26.1.10909125/simpleperf/bin/android/arm64/simpleperf`, 4,043,608 bytes).

### 3.16 Desktop windows, screens and cursors (hand-off to W5)

59 files use `devicePixelRatio` (58 times), `FramelessWindowHint` (12), `setOverrideCursor` (10), `QCursor.pos`
(6), `primaryScreen()` (4), `availableGeometry` (3), `Qt.Tool` (3), `screenAt` (1), `WindowStaysOnTopHint` (1)
(`grep -o | sort | uniq -c`). These are about desktop windows, which never appear on the Quest; W5
(`vr-only-gaps.md`) owns them.

---

## 4. Replacements in detail

### 4.1 How Fission's Python reaches Android's Java APIs

PySide6 6.8.3 for Android does **not** expose Qt's JNI classes to Python: `strings QtCore.abi3.so` finds no
`QJniObject`, `jni` or `QAndroidApplication` (`wheelpeek/`). Options:

| | C++ with Qt's `QJniObject` (recommended) | pyjnius 1.9.0 |
|-|-|-|
| Already in the project | yes: `src/Mod/Fission180XR/xr_android.cpp:12-13, 59-77` uses `QJniEnvironment` / `QJniObject` | no |
| Finds the app's own Java classes from any thread | yes: Qt keeps the app's class loader (`qjnihelpers.cpp:282-294`) and loads classes through it (`qjniobject.cpp:378-424`); attaches threads (`qjnienvironment.cpp:64-80`) | gets the Java VM from `libnativehelper` on API 31+ for non-SDL apps (`jnius_jvm_android.pxi:8-12, 29-40`); app classes need extra care (**guess**) |
| Cost | a few hundred lines of C++, no new library | a Cython extension to cross-compile; Java reflection at run time |
| Licence | Qt (already shipped) | MIT (`LICENSE`) |

Proposed small native API (one module, e.g. `Fission180Android`, or the Android part of Fission180XR), every
function returning a plain value and never raising into Qt:
`protect(bytes)` / `unprotect(bytes)` (Keystore, 4.3); `ca_certificates()` (DER list, as Qt's own
`QtNative.getSSLCertificates`, `QtNative.java:393-418`); `last_exit()` (reason, description, trace; 3.14);
`device()` (`Build.MODEL`, Android version); `open_url(url)` and `share_file(path, mime)` (FileProvider);
`install_apk(path)` (4.5); `all_files_access()` / `ask_all_files_access()` (2.2); `play(name)` (SoundPool, 4.7);
`multicast_lock(on)` (NAS name lookup, 4.2); `log(prio, text)` (`__android_log_write`, needs no Java).

### 4.2 The NAS over SMB

#### 4.2.1 Client options

| | pysmb 1.2.15 | smbprotocol 1.17.0 | libsmb2 (7.0.0 in VLC's build) |
|-|-|-|-|
| Language | pure Python (`py3-none-any` wheel, 85,631 bytes) | pure Python, but needs `cryptography` (Rust + C) | C library |
| Licence | zlib/libpng; deps pyasn1 (BSD-2-Clause), tqdm (MPL-2.0 AND MIT) | MIT; deps pyspnego (MIT), cryptography (Apache-2.0 OR BSD-3-Clause) | LGPL-2.1-or-later (library: `COPYING` "version 2.1 of the License, or (at your option) any later version"; *verification: was "LGPL-2.1"*), libdcerpc BSD-2-Clause (`README`) |
| Protocol | SMB1 and SMB2 (dialects 2.0.2, 2.1: `smb2_constants.py:53-55`) | SMB 2.0.2 to 3.1.1, encryption, signing; measured dialect `0x311` | SMB2 and SMB3, "seal: Enable SMB3 encryption", "sign: Require SMB2/3 signing", NTLMSSP built in (`README:85-91, 124-130`) |
| Android build | nothing to build; imports on Python 3.11.14 (checked) | `cryptography` has no Android wheel on PyPI (51.0.1 file list; whether Chaquopy's own package index has one: unverified) | builds with the NDK (VLC's contrib builds libsmb2 7.0.0 for every non-Windows network build, Android included: `videolan/vlc contrib/src/smb2/rules.mak:2-3, 5-9`, *cite widened by verification*; that VLC's Android release ships it: unverified; Fission's own NDK build not tried) |
| Read CPU per MB (sandbox, loopback, 3 runs) | **0.0012-0.0016 s** | 0.0053-0.0058 s (0.0052-0.0054 with `encrypt=True`) (*verification: was "0.0052-0.0058"; the three plain runs are 0.0054, 0.0053, 0.0058*) | not measured |
| Write CPU per MB | **0.0006-0.0009 s** | 0.0028-0.0033 s | not measured |
| Read speed (loopback, CPU-bound, shared cores) | 128-434 MB/s | 74-128 MB/s | "high performance ... zero-copy" (`README:3-4`), not measured |
| Import: CPU / added memory | 0.068-0.069 s / **+12.3 MB** (22.8 vs 10.5 MB RSS) | 0.098-0.110 s / +23.7 MB (34.1-34.2 MB) | not measured |
| Peak RSS holding the 32 MiB file twice | 56-57 MB | 133-153 MB | |

(Sandbox x86_64, Python 3.13.18 venv, Samba 4.19.5 on `127.0.0.1:4450`, 32 MiB random file,
`bench/smb_bench_python.txt`, `bench/smb_import_rss.txt`. Loopback has no Wi-Fi latency; the Quest's cores are
slower: ratios between clients are the useful part. Encryption showed no extra cost here because x86 has AES
instructions; the Quest's ARM cores have them too: **guess**.)

**Recommendation:** pysmb first (no build, lightest, fastest of the two measured, permissive licence). Its limit
is SMB2.1 without SMB3 encryption: if Luca's NAS is set to "SMB3 only" or "encryption required", pysmb cannot
connect, and libsmb2 (C, LGPL-2.1: dynamic linking keeps Fission's licence simple) becomes the client. Do not
use smbprotocol (heaviest, needs `cryptography` cross-built).

#### 4.2.2 How Fission would use it (proposal for wave 2)

- A new place kind `"smb"`: host (stored as an IP address; NetBIOS / `.local` names may not resolve on Android:
  **guess**, pysmb's NetBIOS lookup is a broadcast that may need `CHANGE_WIFI_MULTICAST_STATE`), share, folder,
  user; the password in the Keystore (4.3).
- One SMB session per place, opened on a worker thread and kept (with SMB2 ECHO as keep-alive), never per look:
  `folder_status` today looks again every 30 s (`REACH_FRESH`, `locations_ui.py:35`).
- FreeCAD opens and saves **local files**, so the NAS works as a mirror: open = download to
  `<files>/places/<id>/<path>` when the NAS copy's size / time differ from the mirror; save = FreeCAD saves the
  mirror, then Fission uploads to a temporary name and renames over the original, keeping today's checks
  ("changed on another computer", `locations_core.py:258-293`; lock notes `.fission180/locks/`,
  `:310-361`) on the NAS's size and time (hashing a remote file means reading it all).
- Offline: open the mirror, queue the upload, say "not yet on the NAS". Data Panel listings come from SMB
  directory listings on the worker thread.

#### 4.2.3 Pure parts stay testable

The mirror rules (what to download, upload, conflict, queue) can be pure Python (`*_core.py`), tested on Linux
against the sandbox's Samba exactly as measured here.

#### 4.2.4 Versions (git) on the Quest

There is no `git` program (probe). The plain store writes `<Design>.versions/`, which the PC's git ignores
(`GIT_IGNORE`, `versions.py:41`), so versions made on the Quest would be invisible to the PC's history. Options:
(a) the Quest writes a "pending version" note next to the design and the PC's Fission commits it at its next
start; (b) dulwich, a pure-Python git (1.2.22, `py3-none-any`, Apache-2.0 OR GPL-2.0-or-later, Python >= 3.10:
PyPI), working on a local mirror of the repository. (a) is far simpler; both are proposals, not tested.

### 4.3 AI keys in the Android Keystore

Android Keystore keys are "non-exportable" and their use is enforced "outside of the apps' processes"
(developer.android.com/privacy-and-security/keystore). The documented pattern is an AES key "authorized to be
used only for encryption/decryption in GCM mode with no padding" (`KeyGenParameterSpec` page, example "AES key
for encryption/decryption in GCM mode").

Design, mirroring the Windows backend (`DpapiBackend`, `secrets_store.py:207-241`, which keeps encrypted blobs in
`secrets.dpapi.json` and takes stand-in functions in tests, `:132-134`):

- `KeystoreBackend` (`name = "keystore"`, `encrypted = True`): `protect` / `unprotect` from the native API
  (4.1), key alias e.g. `fission180-secrets-v1`, IV + ciphertext base64 in `secrets.keystore.json` in the private
  folder (2.2).
- `Store._choose` (`secrets_store.py:406-425`): `if is_android(): return KeystoreBackend(...)` **before** the
  Linux branch; like Windows and macOS it never falls back quietly to the plain file (`:449-453`).
- `android:allowBackup="false"` (or a backup rule that leaves the secrets file out): the Keystore key never
  leaves the device, so a restored blob would be useless anyway.
- Unit tests with fake `protect` / `unprotect`, as the DPAPI tests do.

### 4.4 TLS certificates

At start, before any HTTPS: get Android's trusted CAs as DER through the native API (the same call Qt makes:
`TrustManagerFactory` + `getAcceptedIssuers`, `QtNative.java:393-418`; Qt uses it for its own sockets,
`qtlsbackend_openssl.cpp:383-386`), turn them into PEM and keep **one** `ssl.SSLContext` loaded with them
(`load_verify_locations(cadata=...)`), used by `update_core` and `ai/providers/_common._opener`. This also picks up
CAs the user installed and Android's own updates. Fallback: Mozilla's bundle (certifi's `cacert.pem`, MPL-2.0) as
Chaquopy does. Reading Android's CA folder directly is not recommended: its location moved in Android 14 (to the
Conscrypt module; **not checked here**, `source.android.com` is blocked).

### 4.5 Updates for a sideloaded APK

Two kinds, chosen by the existing "core" id (`update_core.installed_core`, `:654-662`: same core = only
Fission's Python changed):

1. **Quick Python update (same core).** A release asset (new role, e.g. `"python"`) holding Fission's Python
   and data for that core (5.1 MB zip of sources or 10.9 MB pre-compiled, plus 6.8 MB of pictures and sounds:
   `qt-on-quest.md:47-48`, *lines moved from :38-41 since this report*). Fission downloads it with today's `update_core.download` (SHA-256), unpacks with
   `safe_extract` (`:536-555`) into the private folder, and switches a pointer; at the next start the app shell
   puts it first on `sys.path` if its core id matches the APK's, and falls back to the APK's copy if that start
   fails (`qt-on-quest.md:559-560`, *moved from :459*). No helper process is needed. Only Python and data, never native code: "Apps
   should load only the binary code that's embedded within an app's APK file" (Android 10 page). Android 14's
   rule that dynamically loaded files must be read-only is written for DEX / JAR / APK files
   (developer.android.com/about/versions/14/behavior-changes-14, "Safer dynamic code loading"); making the zip
   read-only costs nothing and is advised anyway.
2. **New APK (different core).** Download, check SHA-256, then `PackageInstaller` (a session that "any app can
   create", committed to install: `PackageInstaller` page) with `REQUEST_INSTALL_PACKAGES` ("Allows an
   application to request installing packages"). Android 14 documents that an installer holding that permission
   is **not** asked to confirm when it is "Updating itself", the session sets `USER_ACTION_NOT_REQUIRED`, the app
   targets a recent enough API (31+ on Android 14) and it declares `UPDATE_PACKAGES_WITHOUT_USER_ACTION`
   (`PackageInstaller.SessionParams.setRequireUserAction`; *verification: the page is not Android-14-specific, it
   lists the target level per Android version, 29+ on 12 up to 35+ on the next; which Android version the
   Quest's Horizon OS is based on was not checked here*); otherwise the system shows a confirmation
   (`STATUS_PENDING_USER_ACTION`). Whether Horizon OS allows either, and whether its dialog appears inside VR:
   **guess**, to test on the headset. Fallback that always works: a Claude session on Luca's PC runs
   `adb install -r`.
3. **Signing key.** Updates install only over an APK signed with the same key; "if you lose your app's signing
   key, you lose the ability to update your app" (developer.android.com/studio/publish/app-signing). One release
   key, created once and kept as a secret of the build (never the sandbox's throw-away debug key): otherwise the
   only way forward is uninstalling, which deletes app-specific storage (2.1).

`update_core.detect_layout` gains `{"os": "android", "kind": "apk"}` and `plan` the kinds `"python"` and `"apk"`;
the Windows / AppImage hand-over code is never reached on the Quest.

### 4.6 Work that today runs in another program

Android allows child processes but only from programs inside the APK (3.1). For the Quest, in order of cost:
(1) run in Fission's process with the XR frame thread keeping VR alive (`qt-on-quest.md:31-40`); (2) a
`libfreecadcmd.so` program in the APK with extracted native libraries; (3) an Android service in its own process
(`android:process`). (2) and (3) each add a second FreeCAD in memory (*verification: a headless one with `Part`
measured 70-72 MB on the PC, see 3.1, not hundreds*); use them only for work that can blow up (the knurl's 830 MB
boolean), where the worker's exit also hands that memory back.

### 4.7 Sounds, fonts, clipboard, dialogs

- **Sounds**: an `_android_backend` in `neon_sound` before the Linux one, playing through Android's SoundPool
  (or AAudio from C) via the native API: no new library, 82 KB of sounds. Qt Multimedia would also work if
  shipped (3.1 MB of libraries); not worth it for five blips that are off by default.
- **Fonts**: `fonts.system_dirs()` adds `/system/fonts` when `is_android()`. How many font files a Quest has
  (scan time): **guess**, measure on the headset; the scan is already lazy and cached.
- **Clipboard**: no change.
- **File dialogs**: native dialogs off from the start on Android (3.8).

### 4.8 Crash log on Android

As in 3.14: exit reasons decide "closed unexpectedly"; tombstone trace for native crashes; Python and FreeCAD
console to logcat; crash files in the external app folder.

---

## 5. Fission features that cannot work on the Quest at first, and why

| Feature | Why not | Evidence |
|-|-|-|
| Simulation (FEM) | needs `gmsh`, `ccx`, a second FreeCAD for Netgen, and FEM modules that are left out at first | `simulation.py:2762-2806, 3062-3138`; `freecad-modules.md:11-12` |
| Manufacture (toolpaths) | the CAM engine runs in `FreeCADCmd`; CAM modules left out at first | `manufacture.py:1328-1450` |
| Designs that already contain FEM / CAM objects | FreeCAD drops unknown objects on open and the next save writes the design without them (*verification, from that report's own correction: Fission's simulation studies and manufacture setups are plain FreeCAD objects and survive; what is lost is a solved study's FEM mesh, solver and results and objects of FreeCAD's own FEM / CAM tools*) | `freecad-modules.md:29-36` (measured there; *lines moved from :25-28*) |
| 3D Print "send to slicer" (and the AI's) | no slicer programs on the headset | `export_ui.py:601-650`, `make_actions.py:173` |
| MP4 video of an animation | no `ffmpeg`; PNG frames still work | `animation_video.py:53-73, 288-300` |
| Heavy pattern builds without a frozen world | the separate build program is missing, so it builds in-process | `pattern_progress.py:14-15, 109-118` |
| Git version history of the project folder | no `git` program; plain copies instead, invisible to the PC's git | `versions.py:562-599, 41` |
| "Allow AI apps to control Fission" and "+ Add an AI" | no Claude Desktop / Gemini CLI / Claude Code on the headset | `ai/bridge.py`, `ai/installers.py` |
| Local AI models at "this computer" | `localhost` is the headset; needs the PC's address | `openai_compat.py:35-36` |
| Cloud folders (Dropbox, OneDrive, Google Drive) | no desktop sync apps; nothing is detected | `locations_ui.py:281-316` |
| NAS as a mounted folder | apps cannot mount shares; needs the SMB client (4.2) | `locations_ui.py:104-142` |
| Open a folder / show in folder | *reworded by verification:* Qt 6.8.3 offers no working way (local addresses go through a FileProvider and are then handed over as `file://`, 3.2); that any Quest app would open a folder is a guess | `qandroidplatformservices.cpp:110-121` |
| Open an exported file, a web page | needs a FileProvider and another app, which leaves VR (guess); for files, Qt 6.8.3's own `openUrl` hands over a `file://` address that Android refuses (3.2), so Fission's native helper must build the `content://` address | 3.2 |
| "Update now" installing by itself | until 4.5 is built: only the release page | probe, `update_core.py:405-408` |
| Report a Problem's saved file | saved to the private folder (`DesktopLocation`) | `report_ui.py:230-239`, `qstandardpaths_android.cpp:213-215` |
| Windows title bar, touchpad gestures | no desktop window, no touchpad | `titlebar_win.py:54-55`, `touchpad_ui.py:173` |
| UI sounds | silent until 4.7 | probe |
| System fonts for sketch text | only FreeCAD's own fonts until 4.7 | probe |

---

## 6. Efficiency (RAM, CPU) found in this code

| Finding | Measured | Fix |
|-|-|-|
| A new `ssl.create_default_context()` for every AI request (`_common.py:69`, also for plain-`http` local servers), and `urllib.request.urlopen` makes its own per connection (update check; `http/client.py:1441-1442` in FreeCAD's Python 3.11) | **5.226-5.473 ms CPU** each (medians of 5 x 200; spread 5.17-6.13 ms) and **0.79 MB** RSS while it lives (3 runs, 50 contexts each: +39.3-39.4 MB), 120 CAs; sandbox x86_64 (`bench/ssl_ctx_bench.txt`, `bench/ssl_ctx_rss.txt`). The Quest's cores are slower (**guess**). *Verification rerun (same script, `env -i`): 5.09 / 5.16 ms with the bundle given as file / text; 0.69 MB (VmRSS) to 0.75 MB (peak RSS) per context, 3 runs each. The "system default paths" line costs 5.47 ms only because the sandbox sets `SSL_CERT_FILE` (120 CAs); without it FreeCAD's Python finds no CA file and the call costs 0.18 ms but can verify nothing (same finding: `app-shell.md:341-343`)* | one shared context (thread-safe for this use: *unverified here*), built once at start with the CA list (4.4). Desktop-safe, wave 2 on `develop` |
| SMB client choice | pysmb: 1/4 of smbprotocol's CPU per MB read, half its import memory (4.2.1) | pysmb |
| NAS looks every 30 s per place | today a `os.path.isdir` on a worker thread; with SMB a reconnect each time would cost a TCP + SMB handshake | one kept session per place, SMB2 ECHO |
| Sounds through Qt Multimedia | 3,085,824 bytes of libraries for 81,582 bytes of sounds (plus FFmpeg libraries the wheel lacks, and camera / microphone permissions: 3.10) | SoundPool / AAudio via the native API |
| Extra FreeCAD processes (pattern, CAM, Netgen) | *corrected by verification:* a headless `freecadcmd` with `Part` is 70-72 MB RSS before its job (3 runs, PC AppImage); the 447 MB (`freecad-modules.md:18`) is the whole GUI Fission | in-process with the XR thread first (4.6) |
| Desktop-only modules on the Quest | `titlebar_ui`, `touchpad_ui`, cloud detection, AppImage / PowerShell update paths, MCP installers | do not enable them when `is_android()` (their import and timers are then never paid) |
| `extractNativeLibs` for helper programs | libraries stored twice (in the APK and on disk) | only if a helper program (4.6) is really shipped |

---

## 7. Wave-2 work list from this audit (desktop-safe first)

1. `is_android()` helper, used before every Linux branch in section 3 (tests: fake `sys.getandroidapilevel`);
   *verification: `quest_mode_core.android_api_level()` now exists, reuse it.*
2. One shared `SSLContext` (desktop gain too), then Android CAs through the native API.
3. `KeystoreBackend` in `secrets_store` (pure part testable with stand-ins).
4. Native API module (4.1) next to Fission180XR's Android code.
5. App shell: `FREECAD_USER_HOME` / `FREECAD_USER_TEMP` (folders made before FreeCAD starts); Python streams and FreeCAD console to logcat; native
   dialogs off at start; `INTERNET` permission; `allowBackup` off or secrets excluded; one release signing key.
6. SMB places (pysmb) with the mirror rules as a pure `*_core.py`, tested against Samba on Linux.
7. Updates: `"python"` and `"apk"` kinds; build step for the per-core Python zip.
8. Crash log: exit reasons and tombstones; `faulthandler.register(SIGUSR1)` for on-demand stacks.
9. Hide or replace the section-5 features on Android, each with a plain sentence instead of an error.
10. `vr_scene` on-top flag through C++ instead of a symbol lookup.

---

## 8. Open questions (need the headset or Luca)

- **Luca's NAS**: make and model, and its SMB settings (lowest / highest protocol, encryption required?). Decides
  pysmb vs libsmb2. Its IP address (fixed?) and whether the share needs a user name and password.
- Does Horizon OS let an app update itself through `PackageInstaller` (silently or with a dialog), and does the
  dialog show inside VR?
- Does Horizon OS show the "access to all files" settings page (or only through adb)?
- Can `adb` read `Android/data/<package>` on the Quest (crash logs)?
- Does Python's `faulthandler` still write its file next to Android's own crash handler?
- Does opening the Quest Browser from Fission leave the immersive app (and come back)?
- `socket.gethostname()` on the Quest; how many files `/system/fonts` holds.
- libsmb2: speed and size once it can be downloaded (the GitHub archive was refused here).

---

## 9. Sources read

Android (developer.android.com, fetched 2026-12-14, copies in `dl/android-docs/`): about/versions/10/behavior-changes-10
(W^X, execve); about/versions/14/behavior-changes-14 (safer dynamic code loading); training/data-storage/app-specific
(removed on uninstall); training/data-storage/manage-all-files; training/data-storage/shared/documents-files (SAF,
Android/data restriction); privacy-and-security/keystore; reference/android/security/keystore/KeyGenParameterSpec;
reference/android/content/pm/PackageInstaller; reference/android/content/pm/PackageInstaller.SessionParams;
reference/android/Manifest.permission (INTERNET, REQUEST_INSTALL_PACKAGES, MANAGE_EXTERNAL_STORAGE);
reference/android/app/ApplicationExitInfo; reference/android/content/ClipboardManager;
reference/android/security/NetworkSecurityPolicy; guide/topics/manifest/application-element (extractNativeLibs,
allowBackup, usesCleartextTraffic); guide/topics/manifest/service-element (android:process);
studio/publish/app-signing; privacy-and-security/security-config.

Qt 6.8.3 (`raw.githubusercontent.com/qt/qtbase/v6.8.3/...`, copies in `dl/qtbase/`): `QtLoader.java`,
`QtNative.java`, `QtClipboardManager.java`, `qstandardpaths_android.cpp`, `qandroidplatformservices.cpp`,
`qandroidplatformfiledialoghelper.cpp`, `qtlsbackend_openssl.cpp`, `qjnienvironment.cpp`, `qjnihelpers.cpp`,
`qjniobject.cpp`.

Others: bionic `libc/bionic/grp_pwd.cpp` (`aosp-mirror/platform_bionic` `main`); Chaquopy runtime
`product/runtime/src/main/python/java/android/__init__.py` (`master`); Chaquopy target 3.11.14-0 and its
`stdlib-pyc` zip (Maven Central); pyjnius 1.9.0 `jnius/jnius_jvm_android.pxi`, `LICENSE`; PyPI JSON for pysmb,
smbprotocol, pyspnego, cryptography, pyasn1, tqdm, dulwich, pyjnius; pysmb `README.md`,
`python3/smb/smb2_constants.py`; libsmb2 `README`, `COPYING` (`master`); VLC `contrib/src/smb2/rules.mak`,
`modules/access/Makefile.am`. Fission and FreeCAD sources as cited.

Sandbox changes outside the repository, for transparency: the Ubuntu `samba` package was installed for the SMB
measurement; the temporary Linux user created for it was removed and the server stopped afterwards.

Scratch (`.fission180-cache/quest-native/platform-code/`): `probe/android_like_probe.py` + `.out`;
`bench/smb_bench2.py`, `bench/smb_bench_python.txt`, `bench/smb_import_rss.txt`, `bench/ssl_ctx_bench.py`,
`bench/ssl_ctx_bench.txt`, `bench/ssl_ctx_rss.txt`; `smbbench/smb.conf`; `dl/` (downloaded sources, sha256 of each in `dl/SHA256SUMS`; branch heads `main` / `master` were read on 2026-12-14);
`wheelpeek/` (PySide6 QtCore binary checked for JNI names); `venv311/` (pysmb, smbprotocol).

---

## Verification (2026-12-14)

**In plain words:** the report holds up. Its main conclusions (Python on the Quest says "linux", so Fission
quietly takes its Linux paths; designs must not stay in app storage; pysmb for the NAS; the Keystore for AI keys;
Android's CA list and one shared TLS setup; APK + quick Python updates) are backed by the sources and I could
reproduce its probe and its TLS measurement. I corrected a handful of details: one count, one benchmark range, a
licence, an outdated FreeCAD line reference, cross-references into sibling reports that moved, and one
overstatement (a second FreeCAD process costs about 71 MB to start, not "hundreds of MB"). I also found two things
the report missed: Qt 6.8.3 cannot open a local file in another app even with a FileProvider, and FreeCAD silently
ignores `FREECAD_USER_HOME` if that folder does not exist yet. Read-only checks; nothing in Fission or FreeCAD was
changed. Scratch: `/tmp/claude-0/s/751019114100/scratchpad/` (probe rerun, TLS rerun, Qt `dev` copy).

### What I checked

| Claim | How | Result |
|-|-|-|
| Every Fission source citation (`path:line`) in sections 1-6 | opened each at the line (`sed -n`) | correct, apart from the corrections below |
| Counts in section 3 | `grep -rn` over `fission180`, `Init.py`, `InitGui.py`, leaving out the 4 files added after the report | `subprocess` 9 files, `openUrl` 12 in 12 (8 local, 4 web), `ctypes` 6, clipboard 8 in 7, `threading.Thread(` 13, one `ThreadingHTTPServer`, none of `multiprocessing` / `webbrowser` / `os.system` / `requests` / `certifi` / `sqlite3` / `dbus`: all correct. `QFileDialog`: 27 calls in **18** files (was 20). Platform branches: 22-24 files by pattern (was 23). Desktop-window counts in 3.16: identical (58/12/10/6/4/3/3/1/1, 59 files) |
| Android-like probe | reran `probe/android_like_probe.py` with FreeCAD 1.1.4's Python, `env -i`, `-I -S` | same output: secrets "file" + warning, layout `linux`, plan `browser`, no Linux sound player, `git` / `ffmpeg` / `sh` not found |
| Chaquopy 3.11.14-0 | `sha256sum` of the stdlib zip (matches); `unzip -l` (`_sysconfigdata__linux_.pyc`; lib-dynload has `_ctypes`, `_multiprocessing`, no `_posixshmem`); `readelf -d _ctypes...so` (no libffi); `strings libcrypto_python.so` (OpenSSL 3.0.18, `OPENSSLDIR "/usr/local/ssl"`); `strings libpython3.11.so` (`getandroidapilevel`, `linux`) | correct |
| CPython 3.11 stdlib lines | FreeCAD's `usr/lib/python3.11`: `sysconfig.py:456-461`, `subprocess.py:1815`, `locale.py:654`, `multiprocessing/util.py:111`, `urllib/request.py:2782-2784`, `http/client.py:1441-1442` | correct |
| Downloaded sources | `sha256sum -c dl/SHA256SUMS` (57 files OK); re-fetched from upstream and compared: `qandroidplatformservices.cpp`, `QtLoader.java`, `qstandardpaths_android.cpp` (qtbase v6.8.3), bionic `grp_pwd.cpp` (main), Chaquopy `android/__init__.py` (master), pyjnius `jnius_jvm_android.pxi` (tag `1.9.0`; PyPI latest is 1.9.0) | identical |
| Qt 6.8.3 lines | read: `QtLoader.java:105-114, 244-254`, `QtNative.java:125-194, 390-420`, `QtClipboardManager.java:30-42`, `qstandardpaths_android.cpp:173-266`, `qandroidplatformservices.cpp:50-150`, `qandroidplatformfiledialoghelper.cpp:180-216`, `qtlsbackend_openssl.cpp:383-386`, `qjnienvironment.cpp:64-80`, `qjnihelpers.cpp:282-294`, `qjniobject.cpp:378-424` | correct; one consequence missed (below) |
| FreeCAD C++ | `ApplicationDirectories.cpp:194-262, 351-370, 422-482, 663-752`, `FCConfig.h:60-62`, `Application.cpp:2495-2500, 3384-3432` | correct except the home-path function cited (below) |
| Android documentation quotes (17 pages in `dl/android-docs/`) | text extracted and searched for each quoted sentence | all quotes found as cited (execve / W^X, uninstall removes app-specific files, allowBackup default "true", cleartext "encouraged to honor", Keystore "non-exportable", GCM example, PackageInstaller "any app can create", silent self-update conditions, `INTERNET`, `REQUEST_INSTALL_PACKAGES`, exit reasons and tombstones, clipboard focus rule, signing key, Android 14 read-only DCL, all-files access) |
| SMB numbers and licences | reread `bench/smb_bench_python.txt`, `bench/smb_import_rss.txt`; PyPI JSON in `dl/smb/`; pysmb `smb2_constants.py:53-55`; libsmb2 `README`, `COPYING`; VLC `rules.mak`; pysmb imported under FreeCAD's Python 3.11.14 | numbers match the raw output except one range; licences correct except libsmb2's "or later"; SMB server not rerun (the author removed its user and stopped it) |
| TLS cost | reran `bench/ssl_ctx_bench.py` (5 x 200) and two RSS probes (3 runs each) with FreeCAD's Python | 5.09-5.16 ms per context with a 120-CA bundle (report: 5.23-5.47); 0.69-0.75 MB per context (report: 0.79) |
| Second FreeCAD process | `AppRun freecadcmd` running `import Part; Part.makeBox(1,1,1)`, `VmHWM`, 3 runs | 71,456 / 72,184 / 71,784 kB |
| Blocked hosts | `curl` | `source.android.com` and `codeload.github.com` refused (403) as stated; `raw.githubusercontent.com` reachable |
| PySide6 6.8.3 Android wheel | `unzip -l`, `readelf -d` on the Qt Multimedia files, `strings QtCore.abi3.so` | sizes correct; no JNI classes exposed (correct); two Qt Multimedia costs missed (below) |

### What I corrected, and why

1. **`QFileDialog` "27 call sites in 20 files" -> 18 files** (`grep -rn 'QFileDialog\.get'`: 27 lines, 18 files).
   Platform-branch file count annotated (22-24 depending on pattern; not wrong enough to replace).
2. **"Each extra FreeCAD process costs hundreds of MB"** (3.1, 4.6, 6): the evidence was the 447 MB of the
   whole GUI Fission. A headless `freecadcmd` with Part measured 70-72 MB. The recommendation (in-process with
   the XR thread first) stands; the cost of the fallback is much smaller than stated.
3. **FreeCAD's home-path citation** (2.1): `Application.cpp:3384-3432` (`Application::FindHomePath`) is no
   longer called; the live code is `ApplicationDirectories.cpp:703-752` (called from `Application.cpp:2498`). It
   also uses `realpath(argv[0])`, not `/proc/self/exe`, when Python is already running.
4. **smbprotocol read CPU range** 0.0052-0.0058 -> 0.0053-0.0058 s/MB for the unencrypted runs (raw output).
5. **libsmb2 licence**: LGPL-2.1-**or-later** (`COPYING`). VLC citation widened to the lines that show the
   library is built for non-Windows targets (`rules.mak:5-9`); "VLC ships it on Android" marked unverified.
6. **Cross-references into sibling reports** that were edited after this one: `qt-on-quest.md` :28-33 -> :31-40,
   :115 -> :121-122, :38-41 -> :47-48, :459 -> :559-560; `dependencies.md:51` -> :61; `freecad-modules.md`
   :16-17 -> :18, :25-28 -> :29-36 (with that report's own correction: Fission's studies and setups survive).
7. **`chat_ui.py:93`** -> `ai/chat_ui.py:93`.

### Added by verification (the report missed these; marked in place)

- **Qt 6.8.3 cannot open a local file in another app** (3.2, 5): `openUrlWithAuthority` builds the
  `content://` address only as a check and then opens the original `file://` address
  (`qandroidplatformservices.cpp:115-120`); Android throws `FileUriExposedException` for that on apps
  targeting 7+; Qt's `dev` branch fixed it. So "declare a FileProvider" is not enough with Qt 6.8.3: Fission's
  own native helper must make the `content://` address. The claim that a FileProvider cannot take a folder is
  not shown by the cited code (a `java.io.File` can name a folder): marked unverified.
- **`FREECAD_USER_HOME` / `_DATA` / `_TEMP` are silently ignored if the folder does not exist**
  (`ApplicationDirectories.cpp:434-442`): the app shell must create them first, or FreeCAD falls back to `/data`.
- **Chaquopy's own comment** says its OpenSSL was patched to ignore `AT_SECURE`, so `SSL_CERT_FILE` may work after
  all (`android/__init__.py:109-110`; unverified). The report quoted only the first half of that comment.
- **Qt Multimedia** needs FFmpeg libraries the wheel lacks and its Android dependency file adds camera,
  microphone, Bluetooth and audio-settings permissions: more reasons for SoundPool.
- **The TLS "system default" figure** depended on the sandbox's `SSL_CERT_FILE`; without it FreeCAD's Python
  loads no CAs at all (0.18 ms, verifies nothing). The 5 ms figures with an explicit bundle are the relevant ones.
- `quest_mode_core.android_api_level()` (added after the report) already is the recommended `is_android()`.
- Qt's event loops pause on suspend only by default (`android.app.background_running`, `QtLoader.java:117-122`).
- Keystore hardware backing on the Quest 3 and the Horizon OS Android version: marked unverified.

### Not checked (still marked in the report)

The Quest-only guesses (Horizon OS all-files page, `adb` access to `Android/data`, `faulthandler` next to
Android's crash handler, leaving VR for the browser, `socket.gethostname()`, `/system/fonts` size, silent
self-update, NetBIOS lookup); the SMB benchmark itself (not rerun); libsmb2 speed; thread safety of one shared
`SSLContext`; Android 14's CA folder move.

### Missing from the report (one line each, not written here)

- Home-relative default folders not listed: `drawing_ui.py:3205-3206` (`~/Documents`), `hardware_catalog.py:108`
  (`~/Downloads`), `simulation_results.py:671` (`~`): on the Quest all land in the private files folder.
- libsmb2 was not measured although `raw.githubusercontent.com` is reachable (sources could be fetched file by file).
- No size or start-up cost for the proposed native API module or for pyjnius (the comparison in 4.1 is qualitative).
