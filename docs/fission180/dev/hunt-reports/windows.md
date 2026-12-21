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

