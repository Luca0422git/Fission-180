# windows: what behaves differently on Windows

Hunt of 2026-12-21, branch `hunt/windows`. The unit tests had never run on Windows; they do now
(`tools/fission180/windows_unit.py`, in the "Windows golden models" job of Fission 180 tests).

## Fixed

New file `fission180/os_files.py` holds the rules (held files, names, console windows). Checks:
`Fission180Tests/unit/test_windows_files.py` unless another is named; "old code" says how the check
failed before the fix.

1. **Black console windows.** Toolpaths (Manufacture), big patterns and the AI's long kernel calls
   start the command-line FreeCAD; on Windows each opened a black window. Cause: no
   CREATE_NO_WINDOW (Static Stress and git had it). Check: every `subprocess` call in Fission is
   read; old code failed on the first of the three.
2. **Versions of a design with an accent or umlaut in its name** ("Pièce", "Größe"): the Data Panel
   showed no version count, and after a rename the whole history was gone. Cause: git writes such
   names as `"Pi\303\250ce"` unless told not to (all systems). Real git in the check.
3. **Versions in a project folder on a mapped network drive (S:).** Git names the folder
   `\\server\share`, so Fission took the project for "not in the repository": "made the project
   folder a git repository" at every save, and Move / Rename lost the history. Checked with a
   linked folder on Linux and with real drives on Windows (see Tests run).
4. **Versions in a folder git refuses** ("detected dubious ownership": a NAS folder that belongs to
   another user). Every save was kept as a copy, but the history asked git and showed nothing.
   Fission now uses the copies there from the start, and shows them.
5. **A design called `[ab]`** also showed the versions of `a` and `b` (git took the name for a pattern).
6. **A file an antivirus, OneDrive or Google Drive holds for a moment**: versions, recovery copies,
   exports, settings, keys and downloaded updates failed on the first refusal. A refused update was
   told as "Could not reach GitHub". Now tried again for about 0.75 s; where a folder refuses every
   rename (Luca's Documents, 2026-10-19), the file is written directly, as finish_save did already.
7. **Export PDF over a PDF open in a viewer** said "Exported" while the old PDF was still there. It
   now says the file is open in another program. Check: scenario `drawing_export`, step A2.
8. **Exports over a file open in another program** (STL, 3MF, OBJ, USDZ, CSV in Excel, DXF, NC
   program, a Fission design): "That folder cannot be written to" or Python's raw error, now "X is
   open in another program. Close it there, or choose another name." A published video whose old
   file is playing is saved as "Name 2.mp4" instead of being thrown away.
9. **3D Print with a slicer picked as a shortcut or batch file**: a body called "Arm&Hand" cut the
   command in two, and a console flashed. Windows opens it itself now (`os.startfile`).
10. **A slicer took over Fission's Interface size** (75 % made Cura 75 % too). All systems.
11. **AI panel: Stop did nothing until the AI spoke again.** Found by the first run of the unit tests
    on Windows (`test_stop_closes_the_connection_at_once`: 10.0 s, limit 5). Shutting the
    connection down does not wake a waiting reader there. The lines are read by their own thread on
    Windows. Check on any system: `test_the_same_where_only_the_reading_can_be_given_up`
    (old code: 10.01 s).
12. **Moving a design whose versions folder is looked into** (Explorer, a sync app): the design moved,
    its versions stayed behind. Also a move to another drive.
13. **Renaming a folder Explorer looks into**: said in plain words. **Renaming "Bracket" to "bracket"**
    was refused as taken (the same file on Windows): by reading, no check (needs the panel on Windows).
14. **Names Windows keeps** (aux, con, com1, also `aux.stl`): a body called "aux" could not be exported;
    the refusal for a folder talked about < > : instead. **Names too long** for the system are
    refused in the Save dialog and in Rename instead of failing in the save.
15. **A script saved by a Windows editor** (UTF-8 with its mark) stopped with "invalid character U+FEFF".
16. **Quick update** (`install_update.ps1`): a Fission folder with [ ] in its path was "not found", and a
    program in `C:\Fission180-beta` stopped the update of `C:\Fission180`. Checks:
    `test_install_update_ps1.py` (old script fails) and part 6 of `test_update_script.ps1`.
17. Export of a drawing never saved starts in the real Documents folder (OneDrive moves it).

## Found, not fixed

- After a crash, "closed unexpectedly" and "open in another Fission 180 window" ask Windows whether the
  old process number still runs. Windows gives numbers out again, so another program can have it: the
  notice then stays away, or the question comes once for nothing. Rare; needs the process's start time.
- FreeCAD's own DWG converter call (`importDWG`) may flash a console window: FreeCAD's file.
- `navbar_display` cannot run at 150 % scaling: the test counts the screen's pixels at the places
  they have at 100 % (its ViewCube step went the same way; `viewcube_click` passes at 150 %).

## Not reproduced

- Clicks, drags and previews off at 150 % scaling: 34 of 35 everyday scenarios pass (below), so nothing
  was found. Real mixed-scale screens (a laptop at 150 % beside a monitor at 100 %) were not tried.
- The "Update now" script with a real installed Fission: `App.getHomePath()` gives backslashes, so the
  suspected "/" in the path is not there. Windows' administrator question cannot be tested on GitHub.
- CalculiX's rare access violation: both Windows simulation runs were green.
- Windows itself was only GitHub's runner (Windows Server 2022), without a person at it: the console
  windows, the slicer shortcut and a PDF held by Acrobat are checked by what causes them, not by eye.

## Tests run

Windows, by hand on this branch (two runs of "Fission 180 tests"; I cancelled the Linux half of each
once the Windows jobs were done, to free the runners):

- Run 50895021778 (9d350ea4): update script green (with the new part 6), simulation green, golden
  `{'pass': 720, 'xfail': 2}`; the job red on purpose: "Windows unit tests: 445 files, 6625 tests, 20
  files failed", the first run ever. One was a bug of Fission (AI Stop), the rest tests made for
  Linux or run with FreeCAD's Python.
- Run 50897965849 (880a6c48): update script green, simulation green, golden `{'pass': 720, 'xfail': 2}`;
  "Windows unit tests: 445 files, 6763 tests, 12 files failed, 10 of them known". The other two:
  `test_ai_docs_review` (it failed on develop 20ace318 itself) and `test_value_limits` (it read a file without saying
  UTF-8: fixed after the run, so not seen green on Windows). Git with a drive letter that stands for a
  folder (S:), a mapped network drive (N:) and `\\localhost\C$`: versions and rename all right.
- `test_ai_docs_review` has been put right on develop since. The Windows job was not run again after
  that (two runs were allowed): its next run on develop should be green for the first time.

Linux, after the last merge of develop (7f04a823): "454 files, 6843 tests, 0 files failed", and 14
scenarios PASS: ai_chat_stream, book_library2_big_pattern, drawing_export, exchange2_export,
export_formats, misc_scripts, polish2_versions, replay_manufacture, send_to_slicer,
sketch_trim_curves, versions_data_panel, versions_link, versions_recovery, versions_save. The full
set of GUI scenarios was not run on this branch.

Linux, before it (develop 20ace318 merged):

- "Windows unit tests: 445 files, 6772 tests, 1 files failed, 0 of them known" (the same runner on
  Linux; the one is develop's `test_ai_docs_review`). `check_waits`: 0. `check_install`: all installed.
- `test_install_update_ps1.py` with PowerShell 7.4.6: 10 passed (the old script: 1 failed, 9 passed).
- Headless, all passed: "headless summary: 1103 calls, 0 failed, 224 tools called, 0 missing", "docs
  summary: 259 items, 0 failed", "agent summary: 81 checks, 0 failed", "rebuild summary: 6 parts, 178
  checks, 0 failed", "rebuild-mcp summary: 15 checks, 0 failed", "recognize summary: 71 parts, 0 failed".
- Scenarios, all PASS: ai_chat_stream, ai_workspace_manufacture, ai_workspace_plastic,
  book_library2_big_pattern, drawing2_sheets, drawing_export, drawing_pdf_archival,
  drawing_pdf_layers, exchange2_export, export_everything, export_formats, export_print,
  flatpattern_step_export, flatpattern_u_channel_dxf, home_screen, misc_scripts, polish2_versions,
  replay_manufacture, report_problem, send_to_slicer, sketch_everyday_part, versions_data_panel,
  versions_link, versions_recovery, versions_save, video_close_hunt.
- At 150 % (`FISSION180_GUI_SCALE=1.5`, new in `gui_env.sh`): 34 of 35 pass. `sketch_everyday_part`
  and `sketch_trim_curves` first failed twice each: the tests' real pointer (`x_input`) was put at
  the unscaled pixel; fixed there, both pass. `navbar_display` fails (see above).

## Change list

- No more black windows flashing up while toolpaths or big patterns are worked out (Windows).
- Version history works for designs with accents in their names, and in project folders on network drives.
- Saving, versions, exports and updates no longer fail because a virus scanner or a sync app is
  looking at the file.
- Exporting over a file that is open in another program says so. Export PDF no longer says
  "Exported" when it could not replace the old PDF.
- Stop in the AI panel stops at once on Windows.
- Send to Slicer works with a shortcut to the slicer and any body name, and the slicer keeps its own size.
- Names Windows cannot use, and names that are too long, are explained when you type them.
- Scripts saved with Windows' Notepad run.
- The quick update works in folders with [ ] in their name.

## For lessons.md

- The unit tests run on Windows now. `open()` without `encoding=` in a test or in Fission reads cp1252 there.
- Shutting a socket down does not wake a thread that reads it on Windows.
- Files: use `os_files.replace_file` / `move_path`, not `os.replace`; programs: `**os_files.no_window()`
  (a unit test looks for it).
