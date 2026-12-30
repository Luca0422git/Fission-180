<!-- A copy of docs/fission180/quick-update.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Fission 180 quick update

Most Fission 180 changes (interface, icons, Press/Pull, dialogs, ...) are Python. They do not need
the multi-hour build: you only swap the Fission 180 module inside the Fission 180 you already have.
A full **Fission 180 build** is only needed when FreeCAD's C++ core changes (rare; MEMORY.md says so
when it happens).

The update works on every Fission 180 layout:

- the **installed** Fission 180 (`C:\Program Files\Fission180`, from the installer): found by itself;
- the **portable** build unzipped anywhere (the folder with `bin\Fission180.exe`);
- a build or a FreeCAD 1.1.4 from before the branding pass (the folder with `bin\FreeCAD.exe`).

## Get it

1. GitHub > **Actions** > **Fission 180 tests** > the newest run with a green tick.
2. Scroll to **Artifacts**, download `Fission180-quick-update-...` (about 44 MB).

## Install it (about a minute)

1. Close Fission 180.
2. Unzip the download: right-click the .zip > **Extract All** (running it from inside the
   .zip does not work).
3. In the unzipped folder, double-click **`install_update.cmd`**.
4. If Fission 180 was installed with the installer, the window says where it found it: press
   **Enter** to update that one. Otherwise (or after typing `n`) a folder picker opens: pick
   your Fission 180 folder (the one with `bin` and `Mod` inside).
5. Read the result in the window, press a key to close it, and start Fission 180.
   **Fission 180 > Diagnostics** shows the build number, the program and the settings folder.

If anything goes wrong, the window stays open with the reason, and everything is also written to
`install_update.log` in the unzipped folder: send that file.

An installed Fission 180 lives under `C:\Program Files`, so Windows asks for administrator
permission: click **Yes**. A second window does the update and shows the result. The portable
build in a normal folder (for example `C:\Fission180`) needs no permission.

Your previous version is copied to `<your Fission 180>\Fission180-backups\<date>` (outside `Mod`,
because FreeCAD loads every folder inside `Mod`). To go back: delete `Mod\Fission180` and copy the
backup folder there under the name `Fission180`. The backups of the last two versions are kept (about
125 MB each); older ones are removed at the end of an update that went well. A backup you give
another name stays until you delete it. Backups can be deleted any time; the uninstaller, and an
update with the full installer, remove all of them with the program.

**"Fission 180's AI connector is running (python)"**: an AI app you set up (Claude Desktop, Gemini
CLI, Claude Code) started Fission 180's AI connector, which runs while that app runs, even with
Fission 180 closed. Press **Enter** and the installer stops it (harmless: the AI app starts it again
next time), or quit the AI app first (Claude Desktop: right-click its icon by the clock > Quit).

**"Access to the path is denied"**: Windows would not let the files be changed. Close Fission 180
(also look in Task Manager for `Fission180` or `FreeCAD`), close every File Explorer window showing
the Fission 180 folder, and run `install_update.cmd` again (right-click > **Run as administrator**
if it still fails).

Without the installer: close Fission 180, delete `<your Fission 180>\Mod\Fission180` and copy the
`Fission180` folder from the download into `Mod`.

**Update now** inside Fission 180 (Help > Check for Updates) uses this same script, started for you
after Fission 180 quits: `install_update.ps1 -Target <Fission 180 folder> -WaitPid <Fission 180's process>
-Restart -Quiet`. It waits for Fission 180 to end, does the steps above without asking anything,
puts the old version back and shows one message with the log's path if something fails, and
starts Fission 180 again when it is done. Before that it lets Fission 180's own Python compile the
new files (`compile_bundle.py`, a few seconds): in `C:\Program Files` a normal start may not save
them, so each start compiled them again. The log is `install_update.log` next to the script, in
`%APPDATA%\Fission180\Fission180\updates\<version>\module`.

The .cmd already starts PowerShell with permission to run the script. The manual equivalent:

```
powershell -ExecutionPolicy Bypass -File .\install_update.ps1
```

## The VR line ended (VR is part of Fission 180 since 0.1.0-beta.4.5.0)

VR was first tried on an update line of its own, **Experimental: VR** (versions
0.1.0-beta.4.3.2.vr.1 to 0.1.0-beta.4.3.2.vr.4, tags `fission180-exp-vr-v<version>`). From
0.1.0-beta.4.5.0 VR is in every Fission 180 as **VR (beta)**, and that line has ended: nothing new
is published on it, and Fission 180 0.1.0-beta.4.5.0 and later never offer anything from it (they
read its tags only to leave them out, and an **Updates from: Experimental: VR** left in the
settings counts as Fission 180 and is removed at the next start). Preferences no longer shows
**Updates from**: Fission 180 is the only line.

- **You have a VR version** (Diagnostics says "Update line: Experimental: VR"): it only looks at
  the VR line, so it does not find 0.1.0-beta.4.5.0 by itself. Switch once: **Preferences >
  General > Updates > Updates from: Fission 180**, **OK**, then **Update now** in the box that
  comes ("Fission 180 0.1.0-beta.4.5.0 is available (you have Experimental: VR ...)"). That is the
  full installer on Windows or the new AppImage on Linux, never the small update (the program
  itself changed); your settings and designs stay. From then on you get the normal updates.
- **You have a normal Fission 180 (0.1.0-beta.4.4.1 or earlier)**: nothing to do. Update now
  offers 0.1.0-beta.4.5.0 like any newer version (the full installer: the program itself changed).
- **You had turned on Diagnostics > Experimental update lines and picked Updates from:
  Experimental: VR** on a normal version: pick **Updates from: Fission 180** again (OK), or the
  old version offers you the last VR build instead of 0.1.0-beta.4.5.0.

For Claude: the rules are `version_core.RETIRED_LINES`; what installs in the field see is tested
with the update code they shipped (`Fission180Tests/unit/test_vr_line_ended.py`), and
`docs/fission180/patch-release.md`, "The VR line (ended)", says what one more VR-line release
would take.
