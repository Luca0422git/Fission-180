<!-- A copy of docs/fission180/dev/lessons.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Lessons for Claude sessions

Mistakes made on Fission 180 and what to do instead, so the next session does not repeat them.
`CLAUDE.md` lists the rules in one line each; this page has the story and the commands. Add to
it when you learn something the hard way (newest at the bottom of its section).

## Releasing

**Claude publishes releases itself when Luca says so.** Luca (2026-12-12): "you're not going to
tell me what buttons to press. You have access to put out quick updates." With his go for that
version (in chat), start the workflow yourself; do not send him to the Actions tab.

- Patch release / quick update of the normal line (always takes `develop`'s newest commit;
  `ref` is the branch whose copy of the workflow runs: `Release`, the default branch):

      gh api -X POST repos/Luca0422git/Fission-180/actions/workflows/fission180-patch-release.yml/dispatches \
        -f ref=Release -f 'inputs[publish]=true'

- Quick update of the VR line (`Release`'s copy of the workflow has no `line` input, so run the
  `experimental-vr` branch's copy; it takes that branch's newest commit and never moves
  `Release`):

      gh api -X POST repos/Luca0422git/Fission-180/actions/workflows/fission180-patch-release.yml/dispatches \
        -f ref=experimental-vr -f 'inputs[publish]=true' -f 'inputs[line]=experimental-vr'

- Before starting: VERSION and `_FALLBACK_VERSION` bumped, a `## <version>` section in
  CHANGELOG.md, `tools/fission180/check_waits.py` run locally (0 fixed waits: the GitHub base
  job fails otherwise), pushed, and **Fission 180 tests green on that exact commit**. The
  workflow refuses otherwise.
- **Push nothing to that branch from the last push until the release has finished**: every push
  restarts the ~50-minute tests and cancels the older run, and the release takes the branch's
  newest commit. Pushing the same commit to a second branch starts a duplicate test run.
- Afterwards: the release `fission180-v<version>` (VR: `fission180-exp-vr-v<version>`) exists with
  its files, the tag points at the commit, and an installed earlier version is offered it
  (`update_core`). Record it in MEMORY.md.
- `gh release download`, `gh pr` and other GraphQL commands are refused in cloud sessions. Use
  REST: a release asset is `gh api -H "Accept: application/octet-stream"
  repos/Luca0422git/Fission-180/releases/assets/<id> > file` (the id from
  `gh api repos/.../releases/tags/<tag> --jq '.assets[]'`).
- The first VR release failed with 403 "Resource not accessible by integration": the publish
  steps use the repository secret `FISSION180_RELEASE_TOKEN` (a classic token, repo + workflow).

## Anything that must look like a real thing

**Start from a reference, never from memory.** (2026-12-12) Luca asked for VR controllers that
look like his Quest 3 controllers. A helper modelled them from memory: the thumbstick and the
face buttons came out swapped on both controllers, the shape was generic, and it had 10,888
triangles a controller. Its own test checked the swapped layout, so the tests were green. I
showed Luca pictures without comparing them to the real thing. He: "did you even consider
looking at what a Quest controller looks like?"

- Find a reference first: an openly licensed model (the WebXR Input Profiles project has the
  real controllers, MIT), photos, or published measurements. Prefer using a good openly
  licensed model as it is over building a look-alike; check its licence, ship the licence file
  next to it, credit it in the README, and never ship a company's logo (Luca: "In place of the
  meta logo, use the Fission logo").
- Tests of layout and size must come from the reference's data, not from what the builder
  believes. A test written from the same wrong belief proves nothing.
- Before showing Luca a picture, put it next to the reference and compare.
- "Low poly" means low: take the budget from the real thing (the real Touch Plus model is
  4,470 triangles) and say the number up front.

## Code that only runs on Windows

The sandbox is Linux; Luca uses Windows. Code that differs on Windows (ctypes symbol names,
DLL names, paths) cannot be run here, so check it against the real Windows build:

    apt-get install -y 7zip                          # (py7zr cannot unpack the BCJ2 filter)
    # download the published Windows .7z (REST, above), then:
    7z e -r win.7z FreeCADGui.dll

and read the DLL's export names (pefile stops at 8,192 exports: read the name table yourself
with `pe.DIRECTORY_ENTRY_EXPORT.struct.NumberOfNames` / `AddressOfNames`). Example (2026-12-12):
VR's handle fix sets FreeCAD's `So3DAnnotation::render` flag through ctypes; on Windows its
name is `?render@So3DAnnotation@Gui@@2_NA`, confirmed exported by the shipped FreeCADGui.dll.

**A full screen window on Windows shows no menu or tooltip over it** (2026-12-14, Luca: "on
flat screen, clicking the View button does nothing"; the VIEW workspace goes full screen).
FreeCAD's 3D view makes the main window an OpenGL window, and Windows takes a full screen OpenGL
window for an exclusive full screen program: menus, tooltips and dialogs open unseen behind it
(Qt for Windows, "Fullscreen OpenGL Based Windows"). The cure is a 1 px border in full screen
(Qt's setHasBorderInFullScreen). FreeCAD's MainWindow.cpp means to set it, but its Qt 6 branch
casts the QWindow instead of its platform window (`nativeInterface<QWindowsWindow>()`) and does
nothing; from Python it is `titlebar_win.full_screen_border`. Linux (xvfb) cannot show this: a
test there only checks that the border is asked for.

## Tests

- **No fixed waits** in GUI tests (`tools/fission180/check_waits.py`: 0 allowed). Behaviour that
  depends on time must read a clock the test can drive (in VR: the frame's time), never the
  wall clock: then the test moves the clock instead of sleeping.
- Some app behaviour still runs on real time: a press held for real opens Select Other (a long
  press). A test click must not let real time pass between press and release: handle what is
  waiting with `QApplication.processEvents()`, not `h.settle()` (which can take a second).
- **A flaky test has a cause: find it before retrying.** Example: a VR panels check failed only
  while another helper ran heavy tests on the 4-core sandbox: the panels deliberately grab a
  slow-to-capture panel less often, and the check assumed captures are always fast.
- VR (branch `experimental-vr`): some checks run only in `tools/fission180/xr_check.sh` stage 3b
  (the real VR module, with eye pictures), not in the normal `vr_app` scenario. After merging parallel work, run xr_check too:
  code one branch removed can still be called by those checks.
- `run_tests.sh` runs FreeCAD on a **link to the live source** (not a copy): do not edit the code
  while a run is going, or it tests a mix of old and new. The run that clears a release is one
  started after the last edit, with nothing changed until it ends.
- Many modules are unit tested **without FreeCAD** (the `*_core.py` ones, and some like
  `vr_pointer` / `vr_scene` that import FreeCAD only inside functions). A new module-level import
  of something that imports FreeCAD breaks them all at once; run the whole unit suite (not one
  file) after changing imports.
- Running `pytest` inside `src/Mod/Fission180` leaves a `.pytest_cache` folder that
  `check_install.sh` reports: use `python3 -m pytest -p no:cacheprovider`, or delete it.
- **Check the result against the input the test gave, not against the code's own reading of
  it.** (2026-12-13) "The drawn controller is exactly at the hand" compared the drawing with
  `hand.grip`, which the old code itself smoothed: the check passed on the old code. Running the
  new steps on the old code (a `git worktree add --detach` of the base commit, the new steps
  copied in) showed it; the check now compares with the pose the pretend headset was told
  (`vr_drive`'s script).
- **VR eye pictures in xr_check are 256 x 256 (0.41 degrees a pixel).** Text in them is a few
  pixels high and one pixel thin: a check on it makes the text big on purpose (S5: a 96-pixel
  sketch font) and compares it with Qt's own drawing of the same text (and its mirror image),
  not with another eye picture (two noisy pictures matched by chance or not at all, 2026-12-13).
- A VR laser held on an **open sketch** never lets the harness settle: VR sends its move again
  every 0.25 s and the sketch answers each with a short timer. A step that aims the laser at a
  sketch, and the one that takes it away, need `while_busy`.
- **Measure a solid's extent on its geometry, never with `BoundBox`.** (2026-12-16, the fillet's
  "stays in the part" check) `BoundBox` encloses a B-spline face's control points (a plate's
  variable round "went 5.2 mm below the plate", the solid did not), and on a shape the window
  has shown it is the display mesh's box, short of curved faces (a slot's half circle 0.036 mm
  short): headless tests passed, three scenarios failed. A face's `optimalBoundingBox(False,
  False)` covers its whole parameter rectangle (past where it is trimmed); edges'
  `optimalBoundingBox(False, False)` plus the vertices give the exact box (`ai/geometry_facts`).
  Test such code with a mesh on the shape (`MeshPart.meshFromShape(Shape=..., AngularDeflection
  =0.5)` leaves the window's coarsest on it).
- **A rule that second-guesses the kernel's blend: try it on blends that end on a narrow face.**
  (2026-12-16, `fillet_robust.strays`) "No face away from the picked edges may lose area" held
  book_params_units' fillet (1.27 mm on an upright edge under a 0.508 mm chamfer) at a false
  limit of 0.51: a round wider than the face its end is on runs on past it and cuts the corner
  of the face beyond (the top), as in Fusion. Only the GUI scenario caught it, after the merge.
  The rule now tells where the cut is: past the edge's end, within the round, is its end;
  beside the edge it ran off (`_round_end`). Before merging such a rule, run the scenarios
  named fillet*, chamfer*, limits_* and the book_* ones with a fillet or chamfer.
- pivy: `coin.SbMatrix(action.getMatrix())` is not a copy (garbage once the action is used
  again); copy with `coin.SbMatrix(action.getMatrix().getValue())`.
- **PySide: keep the parent's Python object while you use what its `findChild` gave.**
  (2026-12-15) A helper `tree()` that looked up Qt's file dialog (made by Qt: a static
  `QFileDialog.getOpenFileName`) and returned only `dialog.findChild(QTreeView, "treeView")` gave a
  view that raised "Internal C++ object (QTreeView) already deleted" at once, with the view on the
  screen: the child's Python side died with the dialog's temporary Python object. Hold the dialog
  in a variable for as long as the child is used.
- **Qt keeps its file dialog's columns, history and view mode in `~/.config/QtProject.conf`**
  (QSettings "QtProject", group FileDialog): outside the throw-away FreeCAD profile, so a test of
  Qt's file dialog sees what an earlier run (or a person) left there. A fix to the columns "passed"
  on the old code because the run before had saved the fixed ones. `file_dialog_columns` removes
  `FileDialog/treeViewHeader` before it opens the dialog and puts it back after.
- **Pick and check a drop-down's choice by its value, not its label.** (2026-12-15)
  `ribbon_luca_linux` E chose "75 % (smallest)" and checked that the list started at 75; once 50 %
  and 60 % were added (for phones) it failed on both lines, and the phone-pass runs did not
  include it. A change to a list of choices: grep the scenarios for its labels and run them all.
- **PySide can hand back the Python object of a deleted item for a new object at its address.**
  (2026-12-15) The Tasks panel's timer walks `children()` and met a `QWidgetItem` (no
  `isWidgetType`) where a new widget was: PySide returns the wrapper it already has for a C++
  address without checking its type, and a layout item Qt had deleted (nothing tells PySide)
  whose Python object was still held somewhere came back. Rare and address-dependent: it showed
  once in `sketch_move_dialog` and not in 8 more runs. A walk over `children()` must skip a child
  that is no QObject (`getattr(child, "isWidgetType", None)`), and code should not keep what
  `itemAt()` / `takeAt()` give.

## A freeze or a slow command

- **Find where it hangs before guessing.** (2026-12-13, Luca's turntable: Extrude froze on a
  platter with engraved letters.) Run the design in headless FreeCAD (`freecadcmd -c` with a
  script that opens it and calls the command, writing progress lines to a file: stdout is lost
  when the run is killed), then `py-spy dump --pid <pid>` (`pip install py-spy` in a venv; add
  `--native` for the OpenCASCADE frames). The hang was Fission's own Python, not OpenCASCADE.
- A profiler stopped by `signal.alarm` must raise a **BaseException**: the code under test
  catches `Exception` everywhere, swallowed the stop and ran on.
- OpenCASCADE costs to know: `Shape.isInside` builds a classifier of the whole solid on **every
  call** (0.17 s on an 831-face body); `Face.isPartOfDomain` builds a face classifier every call
  (1 ms on a letter's spline wall). Test boxes first, remember sample points, and count the
  costly calls (`extrude_bodies.WORK`): a test that checks the count is the same on every
  machine, a time limit is not. A check that can still run long gets a budget and a safe answer.
- Uploaded designs are Luca's own: keep them in the scratchpad, never commit them; build a
  test design that has the same trouble (`extrude_beside_check._platter`).
- **A workspace that only shows the design must switch off Fission's own selection too**, not
  only FreeCAD's selection node (2026-12-14, Luca's "Clicking on a face will freeze the program
  for 3 seconds" in View). selection_ui handles the mouse before FreeCAD: a press that moved a
  few pixels (a click that slid; in VR a trigger held past 0.4 s) was its selection box, which
  looked through all 6,518 faces, edges and corners of the turntable (4 s) and selected what it
  found. A test click with a still mouse never showed it: drag a little, and count the costly
  calls (`view_workspace_clicks` counts `_elements_in`, picks, Select Other, Component Drag).

## Changing files

- **Agents' edits can turn a FreeCAD file's CRLF line endings into LF** (2026-12-14: Mesher.cpp,
  DrawTemplate.cpp): check `git diff --ignore-cr-at-eol` and restore the endings before committing.
- **Changing docs under `docs/fission180/` means `tools/fission180/make_ai_docs.py`**, or
  `test_ai_docs_contract` fails.
- **Backporting one upstream fix: read its commit message and find its companions first.**
  (2026-12-14) A one-line fix in Qt's Android plugin had a sister commit of the same day and the
  same bug numbers on Qt's Java side; taken alone it would have moved every tap by the window's
  position twice. List the commits between the two tags (`git clone --bare --filter=blob:none
  --shallow-exclude=<older tag> --branch <newer tag> <repository>` works here) and check what
  actually ships.
- **Porting a fix from the VR line (`experimental-vr`) to `develop`**: take the PC part only
  (`git diff <c>^ <c> -- <files> | git apply --index`, a message naming the source commit), then
  grep the ported files for `pointer`, `vr_`, `quest_`, `flat_mode` and `touch_input`: none may be
  imported or called on the PC (2026-12-15, the port for 0.1.0-beta.4.4.0).
- **Never read `edge.Curve` (or `face.Surface`) bare on edges you did not pick yourself.**
  (2026-12-15, Luca's Body1) A degenerated edge (a sphere's pole, where a revolved round runs
  into its axis) and an edge with no 3D curve raise TypeError "undefined curve type", so one
  such edge made `query_geometry` and every fillet selector with type / parallel fail for the
  whole body. Classify edges with `fission180/edge_kind.py` (`describe` / `kind` never raise
  and say why; `curve` / `is_line` / `is_circle` / `type_id` are the strict readings).
- **Moving a widget out of its parent breaks every `findChild` that looked for it there.**
  (2026-12-15) The sketch panels' OK / Cancel were lifted above the Tasks panel's scroll area
  (`sketch_panel_buttons.float_buttons`); Trim / Extend / Break's panel still searched itself
  for its Cancel to hide it, found nothing, and showed a Cancel it must not have, and a test
  could no longer find Done (both release runs failed on `sketch_modify_panels`). Grep code
  and tests for the moved widgets' object names, use the helper's `find`, and run every
  scenario that names them, not only the ones the change was made for.
- **A dialog's Enter button: make it the default only once its button box is in the dialog.**
  (2026-12-15, found on the Quest: Enter in the Save window closed it without saving.)
  `setDefault(True)` before the box is in the dialog is not recorded, and a second call does
  nothing (Qt returns when the flag is unchanged); the dialog then picks its first auto-default
  button in the tab order when it shows: Save in Windows' and KDE's order (the sandbox's, CI's),
  Cancel in macOS's, GNOME's and Android's. Use `dialog_enter.enter_button` (it warns when the
  button is not in its dialog yet), and check a dialog's Enter in every order with
  `Fission180Tests/gui/versions_input.use_button_layout` (scenarios `save_enter`, `dialog_enter`).
  Fission's dialogs were checked the same day (about 30 played in every order, the rest read): a
  plain button made the default and then put straight into the dialog's layout is recorded (Qt
  records it when the button's own parent changes); one inside a button box or another holder
  widget is not. Found that way: Enter in Connect a cloud or NAS pressed Browse... on every
  platform (the first button in the tab order), and closing a changed older version Enter
  pressed Don't Save (no Save there, so Qt picked the first button): it is Cancel now. A dialog
  that names no Enter button gets Qt's pick: a button box's first Accept button, else the first
  button in the tab order.

## Helpers (subagents)

- Start them with `isolation: worktree` and tell them to use only basic tools (they got stuck on
  permission prompts otherwise).
- Several helpers running GUI tests at once on the 4-core sandbox make timing checks flaky; do
  not start a C++ build while others test.
- Check what a helper says it could not test (e.g. "Windows untested") before shipping, and read
  its tests as critically as its code.
- **Pushing every few minutes cancels every CI run** (2026-12-14: none finished for hours): run
  the unit suite locally (`tools/fission180/run_tests.sh --only unit`) while many agents commit,
  and let CI finish on a quieter branch (develop).

## Working with Luca

- He wants results, not instructions: do what Claude can do itself (builds, releases, checks)
  and tell him what happened, in plain language.
- Ask him only what only he can decide, in one message.
