# The window with all six new things in it: looked at with a beginner's eyes

Branch `track/all-window`, 2026-12-23. Looked at in Neon, Dark and Light, at 1920 x 1080, 1366 x 768 and at 150 %; clicked with a real mouse and typed
with real keys on Linux. **Not tried:** Windows, and the real renderer (its download is blocked here: a stand-in made grey pictures, so
the Render dialogs were looked at, not the pictures).

## Wrong, and right now (worst first)

1. **F6 (Fit) made the part smaller.** Each press framed the grid and not the part, in every workspace. Six of six presses are right now. The old tests
   switch the grid and the camera's movement off, so none saw it. Test: `fit_while_grid_follows`, fails without the repair.
2. **Code started from the search (S, "code", Enter) was finished before you saw it**: letting go of Enter pressed OK too. Test: `search_enter_once`.
3. **OK seemed to do nothing on a small window**: the line that says why was below the dialog's edge. It scrolls into view now, in every dialog.
4. **Study Materials said steel has no thermal conductivity.** The solver did use the right number (50); only the text was wrong.
5. **Neon Lights showed no tick boxes in lists** (Configure..., Export Configurations): black on black.
6. **The search did not know a beginner's words**: clay, sculpt, vibration, stress, simulate, realistic found nothing. They do now, also from Design.
7. **Most greyed commands did not say why**; Render said it at the end of a long text. It is the tooltip's first line now, for all. Test: `grey_says_why`.
8. **With a lattice as the only body, Fillet, Shell and Mirror said "make a solid first".** They say now: do it before the lattice, and how. I did what it says with the mouse: it works.
9. **Results Details**: "Per body" lay over the last mode; -1.6e-12 stood where 0 belongs; an empty Deformation box in Thermal.
10. **Form**: F6 did not show the open form; Flatten, Straighten, Pull and Thicken had boxes called "For Select Plane" that counted only sometimes (they come when needed now); texts cut off at both ends;
    "Click a corner + 1 more" (a sentence taken for a list); "T-Spline" is Autodesk's word and is gone; "Box" twice in the right-click menu.
11. **Code**: what is wrong is said right under the program, not at the end of the dialog. **Scene Settings**: its small picture is on top.
12. **Configuration table**: an empty table said nothing; it says what to do next. **Lattice**: two rows were both called Cell Size; tips for its choices.
13. **New Study**: what is not there yet is faint, and the chosen type no longer looks switched off.

## See it in five minutes

1. New design, S, type `clay`, Enter: Create Form. CREATE > Box, press OK at once: it says what is missing. Click a plane, OK, then F6.
2. CREATE > Box in a new design, MODIFY > Volumetric Lattice, OK. Then MODIFY > Fillet: read what it says.
3. Hold the mouse on CONFIGURE > Configuration Table while it is grey.

## Tried, and it held

- Every new dialog left halfway by another workspace, another design, closing the design, Undo and Esc (40 cases), and quitting with four of them open: no half-made step, no error.
- 0, negative, huge numbers and letters in Box, Sphere, Lattice, Render, Scene Settings and Thermal Loads: refused in words that say what to do.
- Tooltips and icons: every command of the new tabs has its text, steps and picture; the icons fit their neighbours in all three looks.

## For you to decide

**In Dark and Light a greyed button or box looks like one that works** (Neon dims them), and ticks in lists are faint. The repair is ready and was looked at, but a test
guards that nobody changes Dark or Light without you, so it is not in: `all-window-dark-light.patch`, beside this page. My advice: take it.

## Still wrong in the new things

- On 1366 x 768 a dialog gets the lower half of the view only, so long ones scroll; SOLVE shows Pre-check there and not Solve (Solve is in its menu).
- Subdivide, Insert Point and Fill Hole have icons that are hard to tell apart when small.

## The ten worst things of the old window

1. Light: the grid is nearly black and drowns the part.
2. Dark and Light: greyed looks like working (above).
3. Dialogs start under the ViewCube, half way down, with OK and Cancel above them (Fusion: at the bottom).
4. Dark and Light: the small arrows of value boxes are missing; only corners of lines show.
5. At 150 % group names are cut in the middle ("MATE...LS", "CONS...TS").
6. SIMULATION > RESULTS: DEFORMATION has no icon, only its name.
7. The search shows names without icon or place: two commands with one name look the same.
8. Neon: the workspace button's text is dark red on red.
9. After a solve, Enter does not close Job Status, which lies over the results.
10. Appearance and Texture Map Controls share one icon; so do Physical Material, Manage Materials and Properties.

Of 154 window tests round what I changed, all pass (one had to learn a reworded sentence). All unit tests pass but two, which come from the join and not from here: the AI connector's texts are over their size limits
(`test_ai_docs_library` 368,139 of 360,000 letters, `test_ai_wire` 106 letters). `look_unchanged` fails only for the CREATE menu, as track G said. `MEMORY.md`, `CHANGELOG.md`, `VERSION` and the look pictures are not touched.
