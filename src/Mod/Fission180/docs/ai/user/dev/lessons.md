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
  `ref` is the branch whose copy of the workflow runs: `develop`, whose copy is the newest.
  `Release` holds the copy of the last release, which can lack steps added since: on 2026-12-17
  its copy had no APK jobs, so a patch started with `ref=Release` would have gone out without the
  Quest app):

      gh api -X POST repos/Luca0422git/Fission-180/actions/workflows/fission180-patch-release.yml/dispatches \
        -f ref=develop -f 'inputs[publish]=true'

- Full release (the compiled part changed): Claude publishes it too, no tag pushed by Luca. Start
  the test build on `develop`'s release commit with the Linux half on Luca's server, and when it
  is green (both platforms, all 11 scenario parts) and Luca has said to release it, publish that
  build's files (the workflow makes the tag; `ref=develop` until `Release` has this mode):

      gh api -X POST repos/Luca0422git/Fission-180/actions/workflows/fission180-build.yml/dispatches \
        -f ref=develop -f 'inputs[platforms]=both' -f 'inputs[linux_runner]=home-server' \
        -f 'inputs[skip_scenarios]=false' -f 'inputs[publish]=false'
      gh api -X POST repos/Luca0422git/Fission-180/actions/workflows/fission180-patch-release.yml/dispatches \
        -f ref=develop -f 'inputs[build]=<build run number>' -f 'inputs[publish]=true'

- There is no VR line any more: VR joined the main line as a beta in 0.1.0-beta.4.5.0, and VR
  fixes go out as normal patch or full releases (`docs/fission180/patch-release.md`, "The VR line
  (ended)").

- Before starting: VERSION and `_FALLBACK_VERSION` bumped, a `## <version>` section in
  CHANGELOG.md, `tools/fission180/check_waits.py` run locally (0 fixed waits: the GitHub base
  job fails otherwise), pushed, and **Fission 180 tests green on that exact commit**. The
  workflow refuses otherwise.
- **Push nothing to that branch from the last push until the release has finished**: every push
  restarts the ~50-minute tests and cancels the older run, and the release takes the branch's
  newest commit. Pushing the same commit to a second branch starts a duplicate test run.
- **A push that changes the patch workflow (or its three tools) starts a trial run of it**, over an
  hour long, which publishes nothing. Beta 7's release, started right after such a push, waited behind
  the trial, shown only as "pending" (2026-12-25). Trials have a queue of their own since then. After
  starting a release, look that it is "in_progress", not only that it is there.
- Afterwards: the release `fission180-v<version>` exists with its files, the tag points at the
  commit, and an installed earlier version is offered it (`update_core`). Record it in MEMORY.md.
- `gh release download`, `gh pr` and other GraphQL commands are refused in cloud sessions. Use
  REST: a release asset is `gh api -H "Accept: application/octet-stream"
  repos/Luca0422git/Fission-180/releases/assets/<id> > file` (the id from
  `gh api repos/.../releases/tags/<tag> --jq '.assets[]'`).
- **A job that does many tests in a row meets its time limit one day.** (2026-12-25) The patch
  workflow's Linux job ran all base tests on one machine: 66 minutes for 0.1.0-beta.4.5.3, 101 for
  6.0.1, 141 or more expected for 7.0, with a limit of 150. The tests workflow had been divided
  over three machines long before. When tests are added, look at how long every workflow that runs
  them takes, not only the tests workflow; the patch workflow now divides them the same way.
- **A test's own time limit is for a hang, not for a slow machine.** (2026-12-25) GitHub's machines
  differ: one took half as long again for everything, and a simulation that takes 10 minutes met
  its limit of 15. "The longest: ..." at the end of a unit job shows at once whether everything
  was slower or one test: compare it with an earlier run. Give a test three times what it takes,
  and look for every limit on the way: this one had two of 15 minutes, in the unit test and in the
  check it runs (`sim_nonlinear_check.solve`), and with only the first one raised it failed again.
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

- **The language of a Windows computer is not the first of `QLocale::uiLanguages()`** (2026-12-31): Qt puts the region format (dates, numbers) before it
  when that is another one, so an English Windows in Germany says "de" first. `language_choice.py` asks `GetUserDefaultUILanguage`.
- **FreeCAD reads the language of its own windows after every module's `Init.py` and before `InitGui.py`:** a setting written in `Init.py` counts for that
  very start. Its menus then say "&Hilfe": ask for a menu by its `objectName()` ("&Help"), never by its text.

## Tests

- **CalculiX reads 20 characters of a number** (2026-12-23): `%r` of a small float is 21 or more, and the exponent's
  last digit is lost: 7.682101638860643e-06 MPa came in as 7.68 MPa, a million times as much, without a word. Write
  `%.13g`. And in a linear solve it gets **springs wrong whose equations hold a corner that is moved some way**
  (*BOUNDARY with a value not 0): a bolted pair moved as a whole got -12 kN in its bolt. Give such a movement as
  forces (`simulation_extras.bolt_offset`). `sim_mistakes_check.py` holds both.
- **CalculiX hangs after "Decascading the MPC's"**: an equation (*EQUATION) over hundreds of nodes ties each to each other, and
  its solver SPOOLES needs minutes to put such a matrix in order. Write it as small sums in extra nodes, added up in a tree
  (`simulation_extras_core.small_sums`): the same result to the last digit, 16 s became 1 s. Found with `gdb -p <ccx> -batch -ex bt`
  after two wrong guesses; look where a slow program is before changing anything.
- **A test that is skipped tells nothing** (2026-12-25): the tests workflow's plain FreeCAD has no renderer, so
  `test_render_configurations_freecad.py` and others were skipped there; a commit was green and failed in the patch
  workflow, an hour later (the importer's `headless_look` hid sketches also while a hidden copy was written: Beta 7 waited
  hours for it). `tools/fission180/get_renderer.sh` now takes the renderer out of the newest release, and the workflow's unit
  jobs use it. Here: run it, then `export FISSION180_RENDERER=$PWD/.fission180-cache/renderer/usr/fission180-renderer`.
- **FreeCAD tells its listeners of every file it writes**, a `saveCopy` too: who changes the design in
  `slotStartSaveDocument` has to look at the file's name (`headless_look._is_the_design`).
- **No fixed waits** in GUI tests (`tools/fission180/check_waits.py`: 0 allowed). Behaviour that
  depends on time must read a clock the test can drive (in VR: the frame's time), never the
  wall clock: then the test moves the clock instead of sleeping.
- Some app behaviour still runs on real time: a press held for real opens Select Other (a long
  press). A test click must not let real time pass between press and release: handle what is
  waiting with `QApplication.processEvents()`, not `h.settle()` (which can take a second).
- **`dumpContent()` is a zip file, with the time in it, in steps of two seconds.** (2026-12-31) Two dumps of the same object are only equal when no such step
  lies between them, so `ahead_check` ("and nothing changed by it") was red once, on the release commit, after many green runs. Compare what is in the zip (`ahead_check._content`).
  The same holds for a saved design (`.FCStd`).
- **"In the next turn" comes in the middle of an opening on one computer and after it on another.** (2026-12-31, the first
  final build of 0.1.0-beta.7.2) FreeCAD lets the event loop run while it reads a file, but not in every opening (most likely
  only once some time has passed: that part was not proved, the two orders were). So what Home put off with `QTimer.singleShot(0, ...)` ran inside `App.openDocument` in the sandbox and on GitHub's
  plain FreeCAD, and after it in the built program on a quick machine: the timeline then took another way, made its whole row in one
  go, and `open_in_pieces` was red twice there and green everywhere else. Whatever hangs on `doc_epoch.opening()` is tested in both orders:
  `read_quickly` in that scenario holds Home back until the file is read. To see an order nobody sees here, log every call with the
  state it found (the row's design, the active one, `opening()`, the timer), then force the other one.
- **A flaky test has a cause: find it before retrying.** Example: a VR panels check failed only
  while another helper ran heavy tests on the 4-core sandbox: the panels deliberately grab a
  slow-to-capture panel less often, and the check assumed captures are always fast.
- VR: some checks run only in `tools/fission180/xr_check.sh` stage 3b
  (the real VR module, with eye pictures), not in the normal `vr_app` scenario. After merging parallel work, run xr_check too:
  code one branch removed can still be called by those checks.
- `xr_check.sh` runs in plain FreeCAD 1.1.4, so it says nothing about our core patches. A copy of the tree made for it needs `src/3rdParty/OpenXR-SDK`:
  without it stage 2 fails and stage 3 is skipped.
- **TechDraw without a window works a detail view out twice** (2026-12-18, drawings hunt 2): its
  no-GUI branch in `DrawViewDetail::detailExec` has no `return`, so a second cut starts in a
  thread nobody waits for. Deleting the detail (or closing its document) while that thread runs
  ends FreeCAD ("terminate ... QUnhandledException"). `drawing.delete_objects` waits for it
  (`drawing.wait_for_detail_cuts`); a headless check that removes a detail some other way must
  call that first. With a window the cut runs once.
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
- **Reproduce a geometry fault on what the feature itself gets, not on shapes you rebuild.**
  (2026-12-17, a taper on two touching sketches: "too steep") The first diagnosis ("the joined
  outline keeps the split where the pieces met; the sharp-corner offset returns nothing") came
  from faces made by hand from the two sketches: those joined into a clean 4-edge outline, and
  the offset copes with split straight sides anyway. The feature never saw them: several
  whole sketches reach Fission 180's extrude through a hidden SubShapeBinder, whose MakeFace
  chains the lines of every sketch it carries into one outline first, so the face ran up the
  shared side and back down it. `isValid()` accepts such a face; `check(True)` says
  "SelfIntersect", `isInside` is wrong for half of it, `makeOffset2D` returns nothing.
  Wrapping the function the feature calls (log what it receives) inside a real `recompute`
  found it in one run. `extrude_prism.unpinched` splits such faces into their areas.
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
- **Every filter that keeps a press must end it when the button is really up.** (2026-12-18,
  hunt_navigation D, E, Z, real X input) A dialog that opens in the middle of a drag takes the
  mouse: the 3D view never gets the release. The middle-drag filter (`orbit_ui`) kept its press
  and swallowed every move after it (nothing lit up under the mouse, FreeCAD's pan pointer
  stayed); a selection box (`selection_ui`) dropped its press but FreeCAD's navigation, which
  had the press, still held the left button (its pointing hand stayed, a middle-drag neither
  panned nor orbited); Pan and Zoom Window (`navigate_ui`) left the closed hand and the box on
  the screen. A move whose buttons lack the drag's button is not enough (Qt makes up such
  moves when a widget appears under the pointer, CI #145): ask `pointer.buttons()` (Qt's own
  record of the real buttons), and when it is up end the drag and hand FreeCAD the release it
  missed if it saw the press, then a move with no button and no key.
- **A press that opens a popup never gets its release, and a release sent with Ctrl leaves
  Ctrl "held".** (2026-12-18, select_other_then_project) Select Other opens its list while the
  button is held: a person's release goes to the list (a popup takes the mouse), not to the
  3D view, so FreeCAD's navigation went on thinking the button was down. And the release
  Fission 180 hands FreeCAD after a box or a list (`selection_ui._release_for_freecad`)
  carries Ctrl so it clears nothing: FreeCAD's navigation takes an event's Ctrl as held
  until an event without it. Both left FreeCAD's pointing hand on the view; a sketch tool
  started next was not seen running (`sketch_mode.drawing_cursor` reads the pointer) and
  Project (P) did nothing until the mouse moved. The list's closing now hands FreeCAD the
  release it missed, and every such release is followed by a move with no button and no key.
  QtTest's release reaches the view directly (only the Ctrl half shows): check a popup
  opened mid-press with real input too (`x_input`).
- **Coin does not count a polyline of ONE point; FreeCAD names a picked edge from Coin's count.**
  (2026-12-18, seam lines) Hiding an edge by cutting its polyline in FreeCAD's line set
  (`SoBrepEdgeSet.coordIndex`) down to one point (`[p, -1]`) stops it drawing, but Coin's
  `SoLineDetail.getLineIndex()` skips such a line, and FreeCAD names a pick "Edge(index + 1)":
  every edge after it got the name of the one before it. The seam_lines scenario still passed
  (the top circle came back as the bottom one, also a circle); replay_02_saturn_v failed at
  stage 9 (the top face clicked in Extrude picked an earlier stage's seam). Shrink such a line
  to no length instead (`[p, p, -1]`: counted, draws nothing; `seam_edges.collapse`), and check
  an edge's name against where the pointer was (the edge passes through the hovered point),
  not only its kind. A zero-length line is still picked right on its point.
- **A rule that second-guesses the kernel's blend: try it on blends that end on a narrow face.**
  (2026-12-16, `fillet_robust.strays`) "No face away from the picked edges may lose area" held
  book_params_units' fillet (1.27 mm on an upright edge under a 0.508 mm chamfer) at a false
  limit of 0.51: a round wider than the face its end is on runs on past it and cuts the corner
  of the face beyond (the top), as in Fusion. Only the GUI scenario caught it, after the merge.
  The rule now tells where the cut is: past the edge's end, within the round, is its end;
  beside the edge it ran off (`_round_end`). Before merging such a rule, run the scenarios
  named fillet*, chamfer*, limits_* and the book_* ones with a fillet or chamfer.
- **A live picture's idea of "impossible": check it against what the step really builds.**
  (2026-12-17, the pictures dragged past the limit, `live_stop.py`) Two rounds of inside
  corners that overlap (two bosses' feet 10 mm apart, rounded 9 mm) build, so "two bands on one
  face must not cross" holds only for outside edges; OpenCASCADE drafts a cylinder past its
  point into an hourglass (two cones meeting at a point) that `isValid()` and `check()` accept
  (`drafting.past_point` refuses it in every way a draft is built since that day: a face whose
  cone radius changes sign between its two ends).
  Every picture's `trouble()` is also run at sizes the step built (golden `live_blend_expect`,
  `live_shapes_check`, `live_stop_check`'s "short"): a picture may stop late, never early.
- **Merge faces after a boolean with `merge_faces.refined`, never a bare `removeSplitter`, and
  measure a part, never trust one number about it.** (2026-12-18, the Tesla Turbine's inlet
  round, `fillet_runout.py`) On the housing built clean, `removeSplitter` merged the round's
  faces and made a new edge 0.000035 mm long, marked "degenerated" though it is not a pole:
  OpenCASCADE's check of booleans found edges off their faces, and the next boolean with the
  part found no overlap at all; `Part.ShapeUpgrade.UnifySameDomain(shape, True, True, False)`
  merged the same faces cleanly. `merge_faces.refined` keeps `removeSplitter`'s merge only when
  it made no new sliver and kept every crease (edge between two different surfaces), else
  UnifySameDomain's under the same check, else the faces as they were; every Fission call goes
  through it. And `removeSplitter` changes its input: the part it was run on failed the check
  afterwards, and UnifySameDomain could no longer merge it (`merge_faces.splitter` runs it on
  `shape.copy(False)`: new topology, the same curves and surfaces; a full `shape.copy()` made
  the merge of the overhang round on Luca's prism fail OpenCASCADE's check, where the merge of
  the part itself passed: fillet_overhang_check's limit fell from 26 to 18.86 mm;
  `fillet_section._splits` ran it on the user's part before every blend). Likewise a fuse
  of that clean housing with a 1 mm round's fill dropped the 57 mm of tube standing out of the
  housing (34,311 mm3, at every fuzzy value) while the same fuse into `shape.copy()` was right:
  check that a boolean changed the part by what you added. I first blamed `removeSplitter` for
  losing the tube's edge on the housing as its
  body holds it (+19,500 mm3): wrong, the fuse before it had come back unorientable (its volume
  596,000 mm3 by OpenCASCADE, 524,000 on a mesh); "the edge is not carried onto the merged
  part" was a check of mine failing, not the merge. OpenCASCADE's `Volume` of that housing is
  up to 6 % apart for one solid (B-spline faces, a part that is not clean): measure a blend as
  the boolean difference with the part, by that small piece's own volume (2068.9 mm3, 2068.3 on
  a fine mesh), never as a difference of two volumes of the part; and not on a mesh when the
  blend is thin (a 0.15 mm round: 4.7 million facets, 7 minutes, 4.6 times off). Check it
  against something OpenCASCADE builds itself (the same tube passed right through: half of
  that round). A document's step blends its body's
  copy of the base (`step.BaseFeature`, the body's coordinates), not `base.Shape` (the
  placement the file gave it): compare with that one.
- **OpenCASCADE's offsets turn a round wall inside out and call the result valid.**
  (2026-12-16, Shell) An inside wall thicker than a round's radius is offset through the axis
  and out the other side: a 12 mm wall in a cylinder of radius 10 came back as a hole of radius
  2 (walls 8 mm), `isValid()` True, inside the part's box, less volume. Every "does it fit"
  check passed, so the limit search said 19.99 mm fitted a radius of 10. A check of a
  thickness measures it (`shelling.thin_spot`: every new corner and edge on the part's surface
  or at least the thickness away from it). And a step-language op that makes a FreeCAD feature
  itself (the AI's `op_shell`) needs the dialog's checks too (`shelling.trial`): it had none,
  and 30 mm in a 10 mm block left a broken solid with "Done". Separately: OpenCASCADE's
  MakeThickSolid did not return in 10 minutes for a sharp inside wall exactly as thick as the
  rounds on the opening's edge (a box with 3 mm top-edge rounds, 3 mm inside; gdb: a loop in
  `IntWalk_PWalking`): a search that builds such a value freezes.
- **Hunt bugs on everyday sequences across tools, not one tool at a time.** (2026-12-17 bug
  hunt) Every tool had hundreds of checks, yet a box with rounded top edges could not be
  shelled at all (every wall "too thick", even 0.5 mm): OpenCASCADE's thick solid gives up
  where the opening meets a round smoothly, and no test made a fillet before a shell. Two
  tests had even written the bug down as expected ("on this part no inside wall fits at all,
  an older and separate matter"; "no Shell made"): when a test says a refusal is expected,
  ask whether Fusion refuses it. `shelling._rim` now cuts the walls out of the part where that
  is exact; a sharp inside wall on a part with no inside corner is built with the rounded join
  (the same solid). A step whose walls FreeCAD's own Thickness cannot rebuild must be
  Fission 180's own step (`needs_own_feature(..., shape)`), or the preview and the file differ.
- **The same fold in the SURFACE tab: Sharp Offset, a tapered arc, a Ruled band.** (2026-12-18,
  the surface bug hunt) OpenCASCADE's intersection-join offset (`makeOffsetShape(..., join=2)`)
  of a cylinder of radius 10 by -15 gave radius 5, by -25 radius 15, by -10 a face of no area,
  all `isValid()`; the arc join refuses. Fission 180's own curve offsets (the extrude taper's
  sampled offset of an open arc, the Ruled band's rulings) passed through the centre the same
  way. A check of an offset measures it: every offset face has area and its middle lies
  |d| from the source (`surface_geom._folded`); a curve moved towards its centre of curvature
  by its radius or more is refused (`_check_past_centre`, the inward part only). Grep for
  every other place a curve or face is moved "sideways" before trusting OpenCASCADE's answer.
- **`if solid.Volume < 0: solid.reverse()` after `Part.Solid(shell)` never fires.** (2026-12-18,
  the surface bug hunt) FreeCAD's Part.Solid of a shell whose faces face in marks the shell
  Reversed inside the solid and reports a positive volume; OpenCASCADE's later work on it goes
  wrong (a 2 mm fillet on a stitched box: invalid, -5496.58 instead of 5974.25). The shell's own
  Volume is signed: turn the shell over first (`shell_solid.solid_of`, used by every place that
  makes a solid of a sewn shell). A check of a solid made from faces fillets or cuts it, not
  only reads its volume.
- **A wall exactly as thick as rounds that meet at a sharp edge: OpenCASCADE never returns, and
  a millionth of a mm off it crashes FreeCAD.** (2026-12-16, Shell) Each round's offset by its
  radius is a line, not a surface; where two such rounds meet at a sharp edge (a box's rounded
  top edges at a corner) MakeThickSolid / MakeOffsetShape (Intersection join) loop. Measured
  with one FreeCAD per value under `timeout -s KILL`: exactly the radius hung, 0.0000003 to
  0.000001 mm off crashed (segfault in `BRepOffset_Tool::Inter3D`), 0.000002 mm and more was
  answered; rounds that meet smoothly, or meet only flat faces, were built. `shelling.collapse`
  refuses that size before the kernel (within `COLLAPSE_TOL`, 0.0001 mm: a hundred times that),
  with words that are not a "too thick" refusal (a drag through 3.00 must not be held there).
  `test_shell_freeze_freecad` runs its check under a time limit and kills FreeCAD's process
  group (run_tests.sh's FreeCAD command is a script: killing only it leaves FreeCAD spinning).
  Still open: FreeCAD's own Thickness feature (a shell with faces taken away, Inside or Outside)
  recomputes in C++ without the check, so a design whose rounds are later changed to the wall's
  thickness (or a file made elsewhere) can still freeze on recompute; that needs a core patch in
  `PartDesign/App/FeatureThickness.cpp` and a full build.
- The `vr_panels` scenario's pretend VR context has **no 3D view until a step sets
  `ctx.view`**; real VR always has one. With no Fission window active (as under xvfb once a
  dialog closed), `vr_keypad` finds the field with the keyboard through the main window of that
  view: a step that relies on it must set `ctx.view` first (2026-12-14: the pad seemed not to
  come for a rename field; only the test lacked the view).
- A Qt list (QListWidget, any item view) lays out rows added from code a moment later: right
  after 40 `addItem`s its scroll bar's range is still 0 (2026-12-14, the VR AI panel's Activity
  list). A check that the list scrolls waits for it in a `done` (`bar.maximum() > 0`).
- A check that a mirrored VR panel shows the desktop's picture (`MirrorPanel.digest ==
  desktop_digest()`) holds only at a moment: a text box with the keyboard blinks its caret every
  half second. Keep what the wait saw when it succeeded (2026-12-14, vr_home_steps Q2), do not
  look again in the next step.
- A `vr_app` run that stops early leaves VR running, and FreeCAD can then crash as it closes
  (SIGSEGV); `run_tests.sh` hangs on that and retries the scenario in a fresh profile. Read the
  first FAIL in `vr_app-result.json` and stop your own run instead of waiting (2026-12-14).
- `doc.saveAs(path)` renames the design: its Label becomes the file's name. A test that expects
  words with the design's name reads `doc.Label` after the save, not the name it was made with.
- In a sketch, Line is FreeCAD's own tool under the hood (`sketch_line.LineChain`), not
  Fission's `sketch_draw.DrawTool`: a test of the tool prompt beside the pointer (`Hint`) needs
  one of Fission's own tools (2-Point Circle, `Fission180_SketchCircle2Point`).
- **A key a person types goes to the widget with the keyboard focus; `h.press` does not.**
  (2026-12-18) `h.press` gives the 3D view the focus and sends the key there, so while a
  drawing tool's value box had the keyboard (after its first click) no scenario ever typed a
  letter into it: a change that sends letters into the box passed every key scenario. A test of
  a key a person types uses `h.keyboard` / `h.keyboard_text` (`si.key` is the same); a tool key
  is checked both before a drawing tool's first click and after it (`sketch_tool_switch` E,
  `tool_switch_any` A, `keys`).
- A right-click (VR's A) a few pixels inside a text box's edge can land on its **frame**, not
  its text area (`viewport()`): Qt's scroll areas open no menu for a mouse context-menu event on
  the frame (2026-12-14, the AI chat's transcript: no menu, the step waited 30 s). Aim at a
  point of the `viewport()`. Find what an event reached with an application event filter that
  logs it, rather than guessing.
- pivy: `coin.SbMatrix(action.getMatrix())` is not a copy (garbage once the action is used
  again); copy with `coin.SbMatrix(action.getMatrix().getValue())`.
- **A Monado run that dies at once with "buffer overflow detected" (FreeCAD exit code 134) is a
  too-long OUT folder**, not the code. (2026-12-14) Monado's socket is
  `<XDG_RUNTIME_DIR>/monado_comp_ipc` and a Unix socket's path holds 108 bytes: every run whose
  path was 108 or longer aborted, every shorter one passed. `xr_check.sh` and `quest_mode_check.sh`
  now move Monado's folder to a short one in `/tmp` when OUT is long.
- **PySide: keep the parent's Python object while you use what its `findChild` gave.**
  (2026-12-15) A helper `tree()` that looked up Qt's file dialog (made by Qt: a static
  `QFileDialog.getOpenFileName`) and returned only `dialog.findChild(QTreeView, "treeView")` gave a
  view that raised "Internal C++ object (QTreeView) already deleted" at once, with the view on the
  screen: the child's Python side died with the dialog's temporary Python object. Hold the dialog
  in a variable for as long as the child is used.
- **PySide: `nextInFocusChain()` makes what it answers a child of the widget asked.** (2026-12-31) The Tab
  order runs through the window itself, so FreeCAD's main window became, for Python, the child of the last box of a
  dialog. The dialog closed, and the main window's Python object and all found through it and kept (the tabs'
  area: the navigation bar, Home) counted as deleted, with the window on the screen. Only
  `focus_chain.along` asks for the chain, and puts it right after. How it was found: `shiboken6.isValid` of the
  object after every call (`sys.setprofile`) during the one step, then `shiboken6.dump` (it lists parent and
  children) in a small program with `QT_QPA_PLATFORM=offscreen`.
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
  (2026-12-15, holder found 2026-12-16) Code walking Qt objects (`allWidgets()`,
  `topLevelWidgets()`, `children()`, an application `eventFilter`'s `obj`) got a `QWidgetItem`
  where a widget was: "'QWidgetItem' object has no attribute 'objectName'" for 30 s in CI's
  `neon_panels` leave_sketch, Neon Lights' pop-up filter logging "no attribute 'isWidgetType'",
  `sketch_qa`, `sketch_move_dialog`. PySide converts a C++ address to the Python object it already
  has registered there, without checking its type. **The holder is PySide itself**: its QLayout
  glue (`addownership-item-at`, `addLayoutOwnership`) makes the Python object of a layout item a
  child of its layout's Python object, so it lives as long as the layout's, whenever Python calls
  `layout.itemAt(i)` / `itemAtPosition()`, or `addLayout()` / `insertLayout()` a layout that
  already holds widgets into one that already belongs to a widget (one object per item, made
  inside PySide). Qt deletes an item on its own when its widget goes (nothing tells PySide; a
  deleted C++-made layout does not release its items' objects either), the object stays
  registered, and the next C++-made widget at that address comes back as it. Found by listing
  the live wrappers after each scenario step (`gc.collect()`, `Shiboken.getAllValidWrappers()`
  filtered to non-QObject `QLayoutItem`s; `gc.get_referrers` of each is its layout's wrapper;
  `layout.indexOf(item)` over the layout's tree tells a live item from a deleted one without
  touching it: calling a method of a stale one crashed FreeCAD). At leave_sketch one went stale
  each time: `sketch_panel_buttons._holding` (Measure and the other in-sketch panels float their
  OK / Cancel) asked FreeCAD's Tasks panel layout for its items; when the sketch closed, the
  dialog's button box and its item were deleted. Fillet's Variable radius points left their rows'
  items stale on each rebuild (`insertLayout` of a filled row, then `deleteLater`). 35 more were
  held from start-up (Home, the ribbon, the Data Panel, the sketch palette: `addLayout`).
  The rule (`fission180/layout_items.py`): `layout_items.add_layout` / `insert_layout` (they
  `release()` what PySide made: `Shiboken.invalidate`, the object stays an empty shell, no longer
  registered), `holding()` / `sub_layouts()` walk a layout through its QObject children, and
  `is_widget(obj)` before calling a widget method on anything a Qt walk or a filter gives.
  `test_layout_items_source` keeps the raw calls out; the `layout_items_released` scenario checks
  none is left after real use. Do not monkeypatch PySide's `itemAt` to trace it: patching a
  virtual method makes it a Python override, Qt's own layout passes then go through Python and
  make (and keep) item objects by the hundred.
- **Never `widget.screen()`: `screens.of(widget)`.** (2026-12-23, parameters_csv: crashes that came and went, each time
  somewhere else.) PySide writes down what a method without arguments gives as a *part of the object asked*, also Qt's
  only QScreen. When that object goes in a loop of references, Python's collector deletes the "part". The same holds for
  `window()`, `windowHandle()` and `thread()`: do not keep the Python object of a window Qt made in a closure or a kept error.
  Found by a small library that prints the stack when `QScreen`'s destructor runs (gdb hid the fault; the place of the crash
  said nothing); made frequent, 1 run in 4, with `GLIBC_TUNABLES=glibc.malloc.perturb=165`.
- **No clock says whether two events are one click.** (2026-12-23, replay_solid_belt_pulley) What takes a press in the 3D
  view on the press itself calls `selection_ui.press_used()`: a preview that takes 3 s sits between a press and its release.
- **`id(widget)` names nothing** for a window Qt made: its Python object is made anew at each look. Mark the widget
  (`setProperty`), as `dialog_fit.LOOKED`.
- **An exception inside a Python `eventFilter` crashes FreeCAD** (SIGSEGV in shiboken's
  `storePythonOverrideErrorOrPrint`, the scenario "did not end cleanly" after a few dozen
  checks). A test's event filter catches everything. PySide6's flags are not ints:
  `int(event.modifiers())` raises; test with `bool(event.modifiers() & QtCore.Qt.ShiftModifier)`
  (2026-12-14).
- The pretend VR module (`fake_xr`) keeps frames begun inside a frame as a stack, each with its
  own render(); the **real module has one begun frame**: a `wait()` while one is begun ends it
  with no pictures (a black frame in the headset). `fake_xr.blank_ends` counts those waits; with
  the real module, compare status()'s "frames shown" with the frames begun (2026-12-14:
  `show_now` inside a frame flashed black on every step of a handle drag on a slow design).
- **Read FreeCAD's output whole before saying a process "ended silently".** (2026-12-16) A
  helper reported that a second AI limit search ("Largest ... that fits here") ended a headless
  FreeCAD at once, exit code 0. No such exit exists (strace: one `exit_group(0)`, after the
  script's last line; 28 searches of every kind in one process, the headless MCP server, the
  window). Its runner was `freecadcmd -c ... 2>&1 | grep -v -e "^\s*(.*%)" ...`. FreeCAD's
  console progress ("Recompute...", then `(8 %)` steps ended by `\r`, never `\n`) leaves its
  line open and is written in 4 KB blocks: a line a script prints right after a search's many
  trial builds can land at the end of a progress line, and that grep drops the whole line,
  the same line on every run. The exit code 0 was grep's (FreeCAD's is `${PIPESTATUS[0]}`).
  Run unfiltered or with `set -o pipefail`; look for your lines anywhere in a line (`grep -ao`,
  or `.replace("\r", "\n")` and `re.findall`, as the unit tests do); mark progress in a file of
  your own; `strace -f -e trace=exit_group,kill` says where a process really ends
  (`Fission180Tests/headless/limit_searches_check.py` keeps many searches in one process tested).
- **A long helical face fools OpenCASCADE three ways** (2026-12-18, threads with one face per
  flank, `thread.py`). (1) Booleans: a face of many turns cut against a coaxial cylinder lost
  the whole groove (M33, M36) or came out a few tenths of a percent off; faces of one turn each,
  starting on the cylinder's seam, do not. (2) `Shape.Volume` (and so mass): FreeCAD measures
  with at most 61 sample points along each edge and across each face's u; an edge of 40 turns
  read 13 % off, an edge of 10 turns 1.6 %, while the shape was right (check a thread's volume
  against `thread_core.class_removed_volume`, not against the mesh: a mesh is too coarse for an
  M3). (3) Sewing faces that share one surface object gave a shell that "cannot be oriented";
  sewing a `copy()` of them did not. What works: one face per turn on one shared surface for
  the booleans, then `Part.ShapeUpgrade.UnifySameDomain` with the vertices kept
  (`keepShapes`), so faces join and edges stay a turn long. (4) `shape.check(True)` (the check of booleans,
  `BOPAlgo_ArgumentAnalyzer`) tests every face for self-intersection: on such a joined face it
  ran for minutes (over 150 s on an M10 thread 15 mm long, 1.3 s with one face per turn), and
  the Pizza Cutter replay hung in a fillet route's "is it clean?" check. Call
  `thread.bop_check(shape)` instead (check(False) on a shape with a one-face thread). (5) A
  Refine (`removeSplitter`) on faces cut by the shared-surface tool joins their edges too:
  wrong volumes again. Cut with a `copy()` of the tool (each face its own surface) where the
  result is not joined with `thread._join`.

- **A TechDraw view is drawn again only when a body it links changes.** (2026-12-17, balloons
  following their parts) Moving a component (its `App::Part` Placement) touched no body, so
  `doc.recompute()` left the drawing's view "Up-to-date" with the part where it stood; the
  new headless check's "the Post moved" passed at first only because the code under test
  wrote a balloon, which touched the view: a later move of the same kind failed. Check a
  drawing change on the view's own lines (`getVisibleEdges`), and know what touched it.
- **FreeCAD's `Mesh.hasSelfIntersections()` reports thin slivers, not only real crossings.**
  (2026-12-18, MESH > Combine's exact booleans) 14 "crossing" facet pairs in a sphere Join
  were pieces whose cut points lay within 0.00001 mm of a chord; an exact test found no
  crossing even after rounding to single precision. Delaunay flips inside each cut triangle
  removed them. Check a mesh result with an exact test before believing that check, and
  compare a volume with the geometry the test really made (a sphere moved by (8, 0.7, 0.3) is
  8.036 away, not 8: the "0.7 % error" was the test's own).

- **A "touching only" call in floating point is not "only touching".** (2026-12-18, the exact
  mesh booleans, round 2) Two cubes stacked in one body, faces triangulated differently:
  20/3 as a float and 20/3 exact differ by 1e-16, so their face triangles overlapped in
  slivers that a tolerance called "touching": inner-wall slivers survived. A fast floating
  test may only decide what is clearly so; everything inside its tolerance goes to the exact
  test (here an integer separating-edge test). And a view test is only a touching test for
  triangles in one plane: one standing across another can look as if it only touches.
- **What only shows the design must not count as a change of the design.** (2026-12-17,
  `undo_fast`) A drawing brings its balloons, centre marks and leaders up to date after a
  recompute, outside any transaction: `undo_fast` counted each of those writes as a script
  change, and the balloon left "Touched" made the next transaction start "not up to date",
  so every Undo / Redo in a design with such a drawing rebuilt the whole design. TechDraw
  objects and a drawing's hidden copies are `undo_fast.derived` now (not counted, drawn
  again after a fast Undo). The same check found Undo of a component's move always rebuilt
  ("Component001 has no shape to put back"): an `App::Part` holds only values. Measure such
  a path with `FISSION180_UNDO_DEBUG=1` (it prints every outside change and each decision),
  as `Fission180Tests/headless/undo_drawing_check.py` does.

- **A FreeCAD routine that takes a tolerance may not keep it: measure.** (2026-12-18, the MESH
  hunt) `Mesh.decimate(tolerance, reduction)` keeps the tolerance on small meshes and stops
  on the reduction factor alone on big ones (179,400 faces: 2.1 mm off "within 0.01 mm").
  Only a test at the size people really use (a scan) showed it; Reduce now measures its result
  (`mesh_distance_core`). Probe a feature at 100x the test size before trusting its words.

### A dialog taken away behind its back (2027-01-01)

`Gui.Control.closeDialog()` calls neither `accept()` nor `reject()`: the panel's window goes, its observers and timers stay, and
each click after it warned "Internal C++ object already deleted". Just before FreeCAD deletes the window it sets the dialog's
`form` to None; `taskui.Panel.form` listens to that and cancels (scenario `dialog_taken_away`). A dialog that is no
`taskui.Panel` must clean up by itself. In a test press Cancel, as a person does.

### "It was flaky before" was a fault in the program (2027-01-01)

`search_enter_once` was handed back as an old flaky test; alone it failed 22 of 24 times. A key held down on Linux repeats as letting
go + press of the same moment, and Qt says `isAutoRepeat()` only when it has read both: on a busy computer one of the letting goes looks
real. Compare `event.timestamp()` (`preview._letting_go`). Run a flaky test ten times alone before believing the word.

### FreeCAD's own words in our language (2027-01-01)

- Titles given to `appendMenu` stay English: FreeCAD hands them to Qt for translation (context "Workbench"), and a translated
  one comes back garbled. `i18n_qt._qt_rows()` gives Qt our translations.
- In Arabic a text without a translation still gets direction marks, so "is it different from the English?" is the wrong
  question: ask `i18n._found()`.

## A freeze or a slow command

- **Find where it hangs before guessing.** (2026-12-13, Luca's turntable: Extrude froze on a
  platter with engraved letters.) Run the design in headless FreeCAD (`freecadcmd -c` with a
  script that opens it and calls the command, writing progress lines to a file: stdout is lost
  when the run is killed), then `py-spy dump --pid <pid>` (`pip install py-spy` in a venv; add
  `--native` for the OpenCASCADE frames). The hang was Fission's own Python, not OpenCASCADE.
- **A dialog slower after a fix: count the kernel's builds per step before guessing.**
  (2026-12-16, the Tesla Turbine's fillet preview, 22 s -> 49 s after the false-limits fix; CI's
  30 s wait ran out.) The suspects (smaller tolerance floors, fuzzy booleans, the thread
  route) never ran there: cProfile around the dialog's steps showed 30 `makeFillet` calls
  instead of 16, all in the new search of the gap past a known limit, nine refused sizes at
  1.5 to 5 s each (OpenCASCADE is slow to refuse near the limit, fast to build). A scratch
  scenario from the replay's checkpoint (`FISSION180_REPLAY_CHECKPOINTS` / `_FROM`) wrapping
  the routes with timed log lines found it in one run; the part written with `exportBrep`
  gave the same builds headless (`fillet_search_builds_check`, counts, not seconds).
- **OpenCASCADE's draft can loop where two drafted surfaces meet.** (2026-12-17) A cylinder
  drafted Symmetric about its middle never came back at 2.5, 3.5, 13, 27, 40 deg... (gdb:
  `Draft_Modification::Perform` in `IntPatch_ImpImpIntersection`, two cones mirrored about the
  plane), while 3, 39, 42 deg took 0.1 s: a freeze at scattered values that a few spot checks
  miss. Found by sweeping the value (90 angles, one FreeCAD per batch, a watchdog that kills it
  and goes on after the value that hung); fixed by never asking for that intersection (each
  side drafted on its own half of the part, `drafting._by_halves`). A watchdog must kill
  FreeCAD's whole process group: `setsid cmd &` can fork, so `$!` is not FreeCAD and the
  "timed out" FreeCAD keeps spinning (16 of them slowed every other test here); Python's
  `Popen(..., start_new_session=True)` and `os.killpg` do it right.
- **FreeCAD's Draft can give a broken solid and say "Up-to-date".** (2026-12-17) A prism's foot
  drafted out past the rim of its base: `State` Up-to-date, the volume even right,
  `isValid()` False. A check of a step that FreeCAD made must look at its shape, not only its
  state (`drafting._broken`, the Draft dialog's `_sound`).
- A profiler stopped by `signal.alarm` must raise a **BaseException**: the code under test
  catches `Exception` everywhere, swallowed the stop and ran on.
- OpenCASCADE costs to know: `Shape.isInside` builds a classifier of the whole solid on **every
  call** (0.17 s on an 831-face body); `Face.isPartOfDomain` builds a face classifier every call
  (1 ms on a letter's spline wall). Test boxes first, remember sample points, and count the
  costly calls (`extrude_bodies.WORK`): a test that checks the count is the same on every
  machine, a time limit is not. A check that can still run long gets a budget and a safe answer.
- **More OpenCASCADE costs that hide in loops** (2026-12-18, fix/ki-slow-steps). On a face with
  hundreds of holes `face.Surface` and `face.normalAt` go over all its edges on **every call**
  (3 ms each with 400 holes: a decal asked them for each of 54,000 mesh corners, five minutes);
  read the surface once and use `surface.normal(u, v)`, turned for a reversed face
  (`edge_faces.normal_function`). `shape.ancestorsOfType(edge, Part.Face)` builds the map of the
  whole shape on every call (6.5 ms on 1,700 faces: Design Advice spent 24 s on it); use
  `edge_faces.EdgeFaces(shape).faces`. `face.tessellate()` uses an angle of 0.1 rad (63 points
  round a 4 mm hole, 9 s for a face with 400 holes, and a second meshing after the 3D view's);
  `MeshPart.meshFromShape(..., AngularDeflection=0.5)` is the view's own (1 s).
- **A slow boolean of many copies: profile inside the kernel before trying tricks.** (2026-12-18,
  the 25-groove knurl.) py-spy `record --native` (not `--nonblocking`) showed the time in the
  pave filler's edge/face and face/face tests of copies whose boxes overlap; tried and dropped
  (no gain or a different solid): fuzzy values, fusing the copies first, cutting in two groups
  (an invalid solid), splitting the copies' faces, pushing coincident faces apart, mirrored
  tool solids. What helped: OpenCASCADE's oriented boxes (`SetUseOBB`, through pythonocc, which
  every FreeCAD build ships: 11.0 -> 8.4 s, the same solid; `pattern_worker.boolean`), not
  repeating the whole-part booleans of a FreeCAD Mirror (`pattern._differences`).
- **Neither FreeCAD's Part nor pythonocc lets other Python threads run during a kernel call**:
  a worker thread does not keep the window alive through one `isValid()`. A command-line
  FreeCAD does (`kernel_outside.py`, as pattern builds and toolpaths).
- A long calculation in a Python thread (NumPy, our own solvers) shares Python's one lock with the window: the view stutters and
  the solve is slower (the airflow: 24 s in the window, 8 s without one). Run it with `own_process.run(function, ..., progress=)`: a
  FreeCAD of its own, the same numbers to the last digit, Cancel at once, and the thread as the way out.
- Uploaded designs are Luca's own: keep them in the scratchpad, never commit them; build a
  test design that has the same trouble (`extrude_beside_check._platter`).
- **A workspace that only shows the design must switch off Fission's own selection too**, not
  only FreeCAD's selection node (2026-12-14, Luca's "Clicking on a face will freeze the program
  for 3 seconds" in View, in VR). selection_ui handles the mouse before FreeCAD: a press that
  moved a few pixels (a click that slid; in VR a trigger held past 0.4 s, or pulled with a jerk)
  was its selection box, which looked through all 6,518 faces, edges and corners of the turntable
  (4 s) and selected what it found. A test click with a still mouse never showed it: drag a
  little, and count the costly calls (`view_workspace_clicks` counts `_elements_in`, picks,
  Select Other, Component Drag).
- **A crash at exit can look like a freeze.** (2026-12-14, Luca: "Closing out of design freezes
  the whole program".) With VR left running as Fission closed, Python's heap was corrupted when it
  ended (SIGSEGV in `free`, 6 exits in 10); FreeCAD's crash handler then called
  `backtrace_symbols` -> `malloc` on the broken heap and waited forever on malloc's lock (py-spy
  `--native`: `__lll_lock_wait_private` under `printBacktrace`). Anything that holds Qt, Coin or
  GL objects for a session (VR) must end on `mainWindowClosed` / `aboutToQuit`, not with Python.
  For a stack at such a crash: `gdb -batch -ex run -ex bt --args .../usr/bin/freecad script.py`
  (give the AppImage's PYTHONHOME to the program with `-ex "set environment ..."`, not to gdb).

- **OpenCASCADE's defeaturing: per face, and it can "succeed" without doing anything.**
  (2026-12-18, Press Pull on complex shapes.) `Shape.defeaturing(faces)` costs about the same
  per removed face whatever the batch (0.18 s per round on a 206-face plate: 18 s for 100); on
  a small piece cut out around the faces (`common` with boxes, then add/remove the difference)
  it is 0.03 s each. It can also return the shape unchanged and valid when it cannot extend a
  neighbour (a bounded B-spline): compare faces and volume before calling it healed. And a
  flat face's `BoundBox` is 0 thick: `BoundBox.intersect` with another flat box can say no;
  `enlarge` it a little first.
- **FreeCAD's sketch tools guess tangency with a tolerance that grows with the zoom.**
  (2026-12-18) `DrawSketchHandler::seekTangentAutoConstraint` takes `0.1 * getScaleFactor()`:
  zoomed out, a line started on a solid arc toward any point came out tied to the arc at both
  ends (a Tangent and a PointOnObject); the solve failed, and the next solve (after those were
  deleted) still shrank the free arc, from the solver's state. Undo such constraints and then
  put the curves back from a snapshot taken at the first click (`sketch_infer._spurious_ties`,
  `_restore_moves`). It shows only with a solid arc and a view fitted round a large sketch:
  a test with one small arc fitted to the window did not reproduce it.

- **A new reader of the inference's click record must check which clicks belong to the shape.**
  (2026-12-18) `_spurious_ties` read a line's ends as the record's first two clicks. After a
  press-and-drag tangent arc the record still began with the click on the joint (the arc's
  step commits while `_applying`, so `commit_signal` never closed it): the line from the arc's
  end was read as clicked from the joint, FreeCAD's Coincident with the arc was left out and
  the line moved (replay_05_carabiner 2 DoF and 227 mm, vr_pointer unjoined; the older readers
  matched each click to a vertex and never noticed). A click on the line's own start (FreeCAD
  makes nothing) is a third click in the middle. Fix: `TangentArc._go_on` starts a new record
  (`Inference.line_restarted`) and the line's end is the LAST click. Whenever Fission 180
  restarts FreeCAD's tool itself, close the record too.
- **A background thread does not unfreeze the window if it calls FreeCAD's C++.** (2026-12-18,
  Simulation's 3 s hand-over of a big study) FreeCAD's C++ calls (`Fem.read`, `writeABAQUS`,
  setting a 160 000-value property) hold Python's lock the whole time, and the window's Python
  (every event filter, timer and command) waits for it. What helped: the slow parts done in
  plain Python / numpy on plain data in the thread (`simulation_io.py` reads Gmsh's UNV and
  writes CalculiX's input itself; the frd numbers are worked out there), and only the steps
  that must touch the document cut into ~0.04 s turns (a generator `Job._slices` resumed by
  `poll()`). Check such work with a test that times every `poll()` with its own clock on a big
  study (`sim_benchmarks` "a big study is handed over without freezing the window": 2.2 s on
  the old code, 0.23 s after), and compare the numbers with the old code's (the same here).
- **CalculiX's face-to-face contact with 10-node tetrahedra gives forces that do not balance**
  (2026-12-18: two pressed blocks, 62 kN at one end and 18 kN at the other, converged without a
  warning). Node-to-face contact on the same input gave the hand calculation within the penalty
  (0.5 % at 50 x E / h, 0.05 % at 500 x E / h). Try every contact formulation on a case with a
  hand answer and read both reactions before trusting one.

- **`shape.translate()` only changes the shape's Placement.** Setting `Placement` right after
  throws the translation away (a clipping box ended up on the wrong side of a plane): make the
  box where it goes (`Part.makeBox(..., origin)`) and then place it. And `face.Surface` is a
  copy: a sheet made from it is a different surface, so `removeSplitter` will not merge the
  faces cut from it with the original (a seam stays).
- **A boolean can "succeed" with nothing done.** A cut with a slab that shares a B-spline face
  came back valid with +0.003 mm^3: compare the volume change with the tool's volume before
  believing it.
- **A GUI test that hangs only sometimes: get the stacks of the stuck FreeCAD with gdb.**
  surface4_presspull froze once on CI (2026-12-18) and passed on the retry; the harness's
  watchdog could not even print the Python stacks (FreeCAD's `sys.stdout` has no file: now
  written through a temporary file). Locally, a watcher ran the scenario with `--repeat 6` and,
  once a `freecad` process lived over 200 s, `gdb -p <pid> -batch -ex "thread apply all bt 40"`.
  It showed a deadlock: the Home page's worker thread ran Python's garbage collector, which
  disconnected a dead PySide connection (Qt's lock held, waiting for the GIL) while the
  window's thread held the GIL and waited for Qt's lock to make a QLabel. Python threads that
  "never touch Qt" still can, through the collector. Cure: `fission180/gc_main_thread.py`
  (automatic collection off, the window's thread collects on a timer).
- **A guessed fix for a flaky test is worse than the flaky test.** 2026-12-21: hunt_undo's "E held
  down" failed once on CI. The guess (Qt takes a held key's repeats for new presses) was never shown
  to be the cause; the guard built on it ignored the same tool key pressed twice within 0.6 s and
  broke sketch_glyphs, sketch_offset_dialog, sketch_infer_undo and tool_switch_any. The same day a
  rounding tolerance "fixed" a stock height of 11 mm for 10 that CI went on showing. "It passes
  now" proves nothing when it also passed before: make it fail first, for the reason you think.
- **Every push to any branch starts the full test run on GitHub** (`on: push`, no branch filter; 75
  minutes, 14 jobs). Helpers on their own branches put `[skip ci]` in every commit message.

- **A design that closes takes the keyboard from whatever box has it, and the box then takes its
  number.** (2026-12-23) `MDIView::canClose` gives the closing view the focus; the value box beside
  Extrude's arrow took the number still being typed and asked the half-deleted view for its camera:
  a crash with every open design. A dialog now goes before its design's views
  (`taskui._design_closing`, a GUI document observer: called before the views go; the App observer
  comes after). Python's stack at such a crash: `faulthandler.enable(open(path, "w"))` in the
  script under test (FreeCAD's own trace shows only C++).
- **A press in VR that does nothing: ask `vr_panels.last_presses()`** (it is in the GUI tests' failure
  messages). To hit a race of a few milliseconds, tie the late event to the pretend hand's frames
  ("13 frames before the pull") and make pictures slow (60 ms each); load alone never hit it.

- **`isSame` is no key for "the same shape elsewhere"** (2026-12-28): a shape whose placement was set to nothing has another place to
  OpenCASCADE each time, so a cache by `shape_id.of` after that never hit, and only counting its hits on the real design showed it.
  `isPartner` compares the shape alone (`overlap_look._Itself`).
- **An OpenCASCADE call that may not come back runs in another program** (`overlap_pool.py`, `kernel_outside.py`): no safe point helps inside it.

## Changing files

- **Agents' edits can turn a FreeCAD file's CRLF line endings into LF** (2026-12-14: Mesher.cpp,
  DrawTemplate.cpp): check `git diff --ignore-cr-at-eol` and restore the endings before committing.
- **A new or changed text that a person sees** is `tr("The whole sentence with {places}.")` or `trn(one, many, n)`, never glued
  together; then `tools/fission180/languages.py check`, `lost` and `update` (`docs/fission180/languages.md`, "For developers").
- **Changing docs under `docs/fission180/` means `tools/fission180/make_ai_docs.py`**, or
  `test_ai_docs_contract` fails.
- **Porting a fix from the VR line (`experimental-vr`) to `develop`**: take the PC part only
  (`git diff <c>^ <c> -- <files> | git apply --index`, a message naming the source commit), then
  grep the ported files for `pointer`, `vr_`, `quest_`, `flat_mode` and `touch_input`: none may be
  imported or called on the PC (2026-12-15, the port for 0.1.0-beta.4.4.0).
- **FreeCAD's sketch trim and split do not look after a curve's helpers** (2026-12-18, the
  sketch bug hunt). A spline's control circles and knot points and an ellipse's axes and focus
  points are curves of their own, tied by InternalAlignment: `sketch.trim` deletes them with
  the curve (and the dimensions on them), `sketch.split` of an ellipse leaves its axes as loose
  construction lines, and the trim also stops at those helpers (an ellipse's axis ends). Code
  that changes a spline or ellipse must leave its helpers out of any "did something else move"
  check and give the pieces their helpers back (`sketch_modify_tools._helpers_before` /
  `_helpers_after`). After a change taken back by abortTransaction a helper's own mark of its
  role can read "None": read the role from its InternalAlignment constraint
  (`sketch_draw_helpers.aligned_to`).
- **A spline from FreeCAD's spline tools comes after its own helpers** (2026-12-18): the
  tool adds a control circle or fit point at each click and the spline last, so remaking a
  spline's helpers renumbers the spline itself; follow it by its geometry id
  (`sketch_spline_edit.close_smooth` returns its new index). To change a spline's shape and
  keep everything on it, give it a shape with as many poles and knots and move its control
  circles, fit points and tangent-handle lines with it in one `set_geometry`
  (`sketch_spline_edit.reshape`); a raised knot (a tangent handle) must stay raised.
- **During a drag FreeCAD does not change the sketch's Geometry** (it moves its solver's copy
  and draws that); what it draws is readable: every curve of one layer and kind
  (normal, construction, internal, external) in one list, in the sketch's order
  (`CurvesCoordinate<layer x 10 + kind>` / `CurvesLineSet<...>`,
  EditModeGeometryCoinConverter; `sketch_curvature_ui.drawn_polyline`). Read it from a
  zero-delay timer after the mouse move, once FreeCAD has drawn.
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
- **A bug fixed in one dialog: look for it in what the other dialogs share.** (2026-12-16) The
  typing race (a second value typed before the preview of a too-big first one caught up: the
  first stayed red, OK did nothing) was fixed in Fillet / Chamfer in 0.1.0-beta.4.4.2, whose
  limit code is its own; `value_limits.LimitedValues`, shared by Extrude, Shell, Draft, the
  Primitives, Gear, Pipe, Thicken and Press Pull, kept "the value edited last" the same way and
  had the same race. `Fission180Tests/gui/limit_race_steps.py` races any of them at the four
  gaps (scenarios `*_typing_race`).
- **A repair that runs after a recompute must stand still while Ctrl+Z has stepped back.**
  (2026-12-18, `drafting.mend`, as `shell_rescue` does) A broken Draft step mended after the
  recompute, in an undo step of its own when the edit's was already closed: Ctrl+Z gave the
  broken step back, the recompute after it mended it again, and the edit before it could never
  be undone. Nothing is repaired while `doc.RedoCount > 0`; the GUI scenario presses the real
  Ctrl+Z / Ctrl+Y (`draft_past_point`, "mended alone").
- **A new method on a mixin: grep the classes that use it for an attribute of that name.**
  (2026-12-16) `LimitedValues._limit_next` (new) was hidden by Pipe's own attribute
  `self._limit_next`: "'NoneType' object is not callable", every refused wall left red; only
  `primitives_qa_pipe` showed it. `test_value_limits.NoClash` now checks both ways.

- **Python document observers get no "restore finished" call.** (2026-12-18, the coil's section
  shown again after opening) FreeCAD 1.1.4's `App.addDocumentObserver` knows no
  `slotFinishRestoreDocument` (`src/App/DocumentObserverPython.cpp` lists the slots it calls):
  a method of that name is never run (`undo_fast._Watch` and `joints._DeleteWatch` have one).
  For "a design was opened or reverted" use `doc_opened.on_opened(callback)`: an opening is
  `slotCreatedDocument`, then `slotActivateDocument` at the end of `openDocuments` (plus a
  moment later for what FreeCAD's window side does after); a Revert (`doc.restore()`, no new
  design, no activation) is objects made while `doc.Restoring`, and the callback waits for the
  flag to go off (FreeCAD runs Qt's events while it reads a file). FreeCAD's restore also switches a hidden
  `Part2DObjectPython` helper back on with no Python on the stack (Visibility saved false in
  both XML files): hide it again there, and keep the design unmarked (`Gui` document's
  `Modified`).
- **A formula given to a FreeCAD property is worked out at the next recompute, not when it is
  set.** (2026-12-18) `Hgt=Wid/2` typed into a sketch tool's box made the parameter Hgt with
  that formula, but Hgt read 0 until the design recomputed: the box refused "The value must be
  more than 0". `parameters._work_out` recomputes the Parameters object alone right after a
  parameter is made from a formula (headless `parameters_check.name_equals_formula`). Read a
  value back only after a recompute of its object (`obj.recompute()`), or compute the formula
  itself (`parameters.compute`).

- **A lambda connected to a menu entry reads its variables when it is clicked, not when it
  is made.** (2026-12-18) A command's options menu set `text, on` for Pin to Toolbar, connected
  `lambda: set_pinned(..., on, ...)`, then set `text, on` again for the new Pin to Shortcuts:
  Unpin from Toolbar pinned (it read the second `on`); `ribbon_customize` and
  `ribbon_luca_linux` caught it. Give each entry's values names of their own (or bind them as
  default arguments, `lambda on=on: ...`).
- **A design saved without a window has no GuiDocument.xml: FreeCAD opens it with every body
  hidden.** (2026-12-18, files bug hunt) What is shown lives only in GuiDocument.xml; an AI's
  headless MCP session, `freecadcmd` scripts and the golden builder write none, and FreeCAD's
  restore then hid each body and showed its sketches (the SciForge fixtures opened as "Sketch 1"
  alone). `opened_look.py` shows the parts after such an opening. A GUI scenario that opens a
  headlessly made file finds this; the headless checks never can.
- **A file named after its design can be someone else's.** (2026-12-18) Recovery copies are
  named after their design ("unsaved-Unnamed" for every new design): the first autosave of a
  new design wrote over the copy a crash had left. Before writing a file keyed by a name, check
  who wrote what is there (`Recovery.copy_key`: the sidecar's session).

- **`Document.Meta` is not undone.** (2026-12-18) Where the timeline's marker stands before a
  sketch or a component was a Meta note: Ctrl+Z put the bodies' Tips back but not the note,
  and the marker came back somewhere else. State that must follow Undo / Redo is a property of
  an object (the design's settings object, `direct.settings`), changed inside the undo step.
- **A body whose only step is suppressed is broken for FreeCAD.** (2026-12-18) Its recompute
  fails with "Tip shape is empty" (Fission 180 keeps it quiet) and FreeCAD then recomputes
  nothing that uses it, even when touched: the copies a pasted occurrence or a Hardware part's
  other places make of it kept their last solid. What must follow such a body is done after
  the recompute, from its state (`instances.follow_suppressed`), not in a feature's `execute`.
  Hiding such a copy is not enough: a hidden solid is still in drawings, the mass and the
  AI's lists. Emptying a shape by hand makes FreeCAD check every link to its elements at once
  ("missing element reference" for a joint on it): do it inside `timeline_ops.quiet()`.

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
- **A swarm has no natural end, but Luca's usage does** (2026-12-18). 30 helpers handed a new round each
  time one finished used half of Luca's weekly allowance in 3.5 hours. Luca had hoped for 80% of the
  work done by then. Each batch of merges also brought new CI failures (fixes from different helpers
  interact), so the release kept moving away. So:
  - Agree a stop point with Luca at the start (a time, or "the release is green").
  - Hand out new rounds only while the release blockers are clear.
  - Say how much usage is going.
- Cloud sessions pushing to helper branches start CI runs that clog the queue: tell them to put
  `[skip ci]` on its own line in every commit from the start. Messages between sessions can arrive
  30+ minutes late.
- Generated files (AI docs, parity-checklist.md) conflict at almost every merge: take develop's side,
  then run `make_ai_docs.py` / `parity.py`.
- **Undo steps: always close them through `fission180/transactions.py`** (`step()`, `undo_step()`,
  `close()`). In FreeCAD 1.1.4 `commitTransaction()` leaves a step open when nothing changed in it
  (a refused command, an OK with no change), and the person's next action then joins it, so one
  Ctrl+Z undoes too much (NC Program, Selection Sets, Remove...; 2026-12-18).
- In tests, measure a part's box with `shape.optimalBoundingBox(False, False)`, never
  `shape.BoundBox`: the quick box surrounds the control points of curved (B-spline) faces, so a cut
  made by a loft can "grow" it by a tenth of a millimetre (sheet-metal reliefs, 2026-12-18).

## Merging two sessions' work on one feature (2026-12-15, VR round 4 into experimental-vr)

- **A conflict hunk that holds two new classes (one from each side) is followed by lines both
  sides shared**: the methods that ended the class each side added (`hit`, `find`). Putting the
  two hunks one after the other gives those shared lines to the second class only: the ≡ menu's
  Messages page lost `find()` and broke at once in its unit test. After resolving, run the unit
  tests of every merged file before anything else, and read the class that comes first.
- **When two sessions built the same feature, keep one and fold the other's findings into it**
  (its review fixes, its tests rewritten for the kept code), not both: two message lines, two
  keyboards or two Esc handlers on one button are what a person must never see. Grep the code
  AND the tests for the dropped module's names (`vr_keys`, `ESCAPE`, the pad's `page`) before
  the first run.
- **A panel that stays a moment after its field went (VR's keyboard: `GRACE_S`) sits in front of
  whatever shares its place** (the ≡ menu's lower rows): a test click on the menu right after the
  field went landed on the keyboard, once in two runs. A test waits for the panel to be put away
  (`visible()` False), not only off its field.

## Working with Luca

- He wants results, not instructions: do what Claude can do itself (builds, releases, checks)
  and tell him what happened, in plain language.
- Ask him only what only he can decide, in one message.
- **His home server builds Linux, every time.** (2026-12-16) He said so for the vr.3 build
  ("make sure you're running this on my server") and meant it for good; it was recorded only in
  that release's MEMORY entry, so the 4.5.0 test builds were dispatched with `linux_runner=github`
  and his server sat idle while GitHub's machine took ~50 min for what the server does in ~30
  (6 min of compiling with its warm cache). Dispatch with `linux_runner=home-server`; a tag build
  uses the server only when the repository variable `FISSION180_SELF_HOSTED` is `true` (this
  session's proxy cannot read or set Actions variables or see the runner list: Luca sets it in
  Settings > Secrets and variables > Actions > Variables). After a build, check the Linux job's
  runner name is `grid-server`.
- **"Speed up releases" means the release, from start to published, checked on a real release.**
  (2026-12-16, 4.5.0) Three things nobody had checked on the build that actually publishes:
  (1) the Windows compile cache works on branch builds (98 % reused on experimental-vr) but a tag
  build can only read caches of its own tag and of the default branch (`Release`, where no build
  runs): every published full release compiled Windows from scratch (4.4.0: 2 h; "Cache not
  found" in its log); (2) the tag compiled the same commit a second time although the test build
  had already made and tested those files (the VR line's "publish the finished build" workflow had
  been deleted at the merge instead of brought to the main line); (3) every patch release's tag
  started a full build too, which compiled for 3-4 hours and failed at its last step (the release
  existed). Now a tag publishes the tested build of its commit without compiling, and a released
  tag builds nothing (`docs/fission180/patch-release.md`, "A full release from a tested build").
  Speed work is done when the log of a real release run shows it, not when a test build does.
  The release workflow publishes and moves `Release` with the release token
  (`FISSION180_RELEASE_TOKEN`): GitHub refuses the workflow's own token a tag or a branch move that
  brings in changed workflow files (403 "Resource not accessible by integration"; 4.5.0's move).
- **ccache on GitHub's Windows runners: `compiler_check = content`.** (2026-12-16) Runners of one image
  version (windows-2022 20261207.648) carry the same cl.exe with different file times (2026-12-07
  22:15 on one, 2026-12-13 22:13 on another: same size, same sha256). ccache's default
  (`compiler_check = mtime`) puts that time in every key, so a cache made on the other kind of runner
  missed every lookup (run 49829013696: 0 of 2600, a 3-hour compile) while a pair on the same kind hit
  99 %. With `content`, diagnosis runs 49902950141 -> 49906423965 on runners of the two kinds: 283 of
  the 285 files hit. Every Windows build prints its cl.exe (size, time, hash); the build workflow's
  input `ccache_debug` (12 minutes of compiling with ccache's debug files, printed) found it.
  Confirmed on a full build (run 50120258000, 2026-12-17): 2558 of 2600 hits (98.4 %), Windows
  38 minutes instead of 3 h 27 min.

## The big bug hunt (2026-12-21, 29 cloud sessions for 0.1.0-beta.4.5.3)

- **`[skip ci]` anywhere in a commit message skips the tests**, also in a sentence about it. Look that a run
  really started after a push that should have one.
- **Merging many branches: the same bug fixed twice in two ways is worse than a conflict**, because git joins
  both without a word (two rules for "parts stay shown after Undo"). After a merge look for the second way
  and keep one. `test_unknown_names` finds what a merge left out: a name used that nothing defines.
- **Let the branch's own author merge the newest develop into it** when more than two files clash: they know
  why each line is there.
- **A cache key made of a time in seconds, a count, or `hashCode()` alone is a bug waiting for a fast
  computer** (addresses are used again at once): hold the thing itself (`shape_id.of`, the text). A check that
  fails "now and then" on CI: hold the clock still and look (`work_clock` in the tests).
- **`edge.isSeam(face)` says True for the straight edge of a half cylinder.** A seam is an edge the face has
  twice.
- **X11 key repeats carry the same time in both halves**: a release and a press with one time stamp is the
  key still held down, not a second press.
- **Windows:** `open()` needs `encoding=` every time; closing a socket does not wake a thread reading from it
  (shut the connection from a timer, or read with a time limit); a file another program looks at cannot be
  replaced: `os_files.replace_file` / `move_path`; start programs with `**os_files.no_window()`.
- **Never leave a QTimer call waiting when there is no window** (headless runs): FreeCAD crashed as it closed.
- **Do not name a scratch script like a Python package** (`h2.py`): FreeCAD imports it instead.
- **FreeCAD's save and its STL, 3MF, OBJ and DXF writers say nothing on a full disk.** After any writer of
  FreeCAD's, check the file (`design_save.whole`, `export.cut_off`), never the return value. A full disk in a
  test: `resource.setrlimit(RLIMIT_FSIZE)` with SIGXFSZ ignored, no root needed.
- **`doc.saveAs` sets the design's file and name before it writes**, and leaves them when it fails.
- **FreeCAD works a link's relative path out only while the design's own file exists**, and not again on
  Save As: `design_save.links_follow`.
- **`slotFinishSaveDocument` comes for every file FreeCAD writes**, recovery copies too: compare the name with
  `doc.FileName` first.
- **A Hole's countersink is changed by FreeCAD while a design opens** (`hole_heads.py` puts it back): compare
  a design opened again with the one saved, not only its picture.
- **A script that types 1 mm beside a point clicks on that point when the view is zoomed out**, and a sketch
  beside other parts keeps its scale after the first size: bring the spot into view first
  (`beginner_input.bring_out`).

## The parity night (2026-12-22, 7 helpers here and 17 cloud sessions)

- **The release has a time limit of its own.** 0.1.0-beta.4.5.3 was cut off after 60 minutes with every test
  passing: the hunt had added so many tests that the release's Linux job needed 66. "cancelled" with no failed
  step means a limit, not a fault. When a round adds hundreds of tests, compare `timeout-minutes` in all the
  workflows with the last times (`gh api .../actions/runs/<id>/jobs`) BEFORE the release.
- **A second try that is likely to fail needs a plan B running beside it**: the corrected commit tested on
  another branch while the first one runs again. A release accepts a green run of that exact commit on any
  branch.
- **One red scenario costs minutes now, not an hour** (2026-12-30): "Re-run failed jobs" ran the whole share of the
  window tests again, about an hour, for one scenario that had failed by chance. A share leaves `scenarios_red.json`
  in its reports; the next attempt of the same run fetches it and runs only what it names (`run_tests.sh --red-of`,
  `red_again.py`), and the whole share when the list is not there or is from another commit or program. The job is
  still red until each of them has passed on its first try: a retry inside a run never counts.
- **The window tests are divided by their known seconds** (`tools/fission180/scenario_shares.py`; `--plan 11`
  says how long each part takes, `--learn LOG...` learns the seconds from a run's logs). Every ninth of them
  made parts of 54 to 85 minutes.
- **Never call FreeCAD's `getElementHistory()`**: with some shapes it never ends and fills the memory (13 GB).
  `lineage.history` answers the same.
- **Plain freecadcmd scripts must set Assembly's `SolveOnRecompute` to false**, as the app does, or components
  inside components jump.
- **Check a new test with its fix switched off BEFORE saying that it guards the fix.** One passed both ways.
- **A name that moved to another module breaks only when somebody clicks** (Save Copy As, after a merge):
  `test_module_names` looks up every name one file takes from another.
- **After merging many branches look at `remaining-gaps.md`**: a table row that one branch closed comes back when "keep
  both sides" settles the conflict. Compare the rows with every merged branch's own copy.
- **A pasted or imported thing is not checked by its own round trip.** Reading FBX, DXF or SVG that this app wrote
  showed nothing; files written by other programs showed mirrored blocks and wrong scales.
- **Never merge in the folder a test run reads from.** `run_tests.sh` copies the module once, at its start, but a
  merge that stops half way leaves `<<<<<<<` lines in product files, and a run started then fails with "invalid
  syntax" in every workspace. One worktree for merging, another (detached at a commit) for the runs.
- **Two helpers fix the same thing in two layers** (a short dimension's number: one in the plan, one on the finished
  sheet). Each was right alone; together the numbers lay on each other, and only the merged run showed it. After a merge
  run the checks of BOTH branches, and keep one rule.
- **A drawing speed is computing time** (`time.thread_time()`), not the clock's: with other programs on every core the
  same picture took 1.35 ms once and 5.1 ms the next time.
- **conda.anaconda.org answered 503 for a moment and ended a build after 2 minutes.** The compile step asks again now
  (three times, only when a server did not answer).
- `shape.copy()` drops the triangles the view made; `Mesh.Mesh((points, facets))` silently drops faces on an edge that
  four share.

## Finished forms and OpenCASCADE (2026-12-23, the sculpting track)

- **`Shape.Volume` is up to 0.3 % off on a finished form** (large patches of many spans). Compare with
  `volume_exact.volume(solid)`; a Join that comes out "bigger than both together" is this.
- **Never cut a smooth body exactly along its middle plane**: the plane runs along the borders of the patches and the
  boolean may not come back, or answers with a broken solid. `split._ways`: a fuzzy value at the exact place first,
  then a hair beside it.
- **`defeaturing` next to two bounded free-form neighbours never comes back**: another process with a limit
  (`kernel_worker.py`), and a Cancel.
- **A hollow form is not an offset**: OpenCASCADE's thick solid gives up as soon as one crease fades out.
  `form_inner.py` makes a second cage instead, `form_shell.py` the solid.
- **The (u, v) of an edge's point on a face: `face.curveOnSurface(edge)`, not `Surface.parameter(point)`**
  (six times faster for all lines of a form). It gives a `Base.Vector2d`: `.x`, `.y`; `tuple()` of it fails.
- **Measure "before" and "after" with the same script on the same busy machine**: `git archive <commit>` into the
  scratch folder and run both in turn. Two of my numbers were the machine's load, not the code.

- **The inside of a wall after later steps is the form's own inside less what is nearer than the wall to a new face**
  (`form_shell_after.py`): grow the step's own tool and cut, round the inside's edges by r - t (outside) or r + t (inside).
  Nothing smooth is offset.
- **A body's Shape and its step's are not `isSame`**: compare corners and area (`form_shell_after._is`).
- **`merge_faces.refined` can break a sound shell of a smooth ring**: look at `isValid()` after it and keep the unmerged one.
- **Exact Subdivide of many faces takes a minute** (`form_knots`); where the shape is fitted again anyway take Simple, or
  halve the whole form (`form_subdiv.refine`: exact, 20 ms).
- **A mesh in the very same place as the clay hides it**, colours and all: no check of numbers shows that, only the picture.
- **A step of a GUI scenario must not wait for work that draws a progress window**: the window's own event loop runs the
  step, which then holds up the work. Start the work inside the step (`form_scan.laid_now`).
- **Work out a brush stroke from the whole line and the surface at its start**, not dab by dab: the same result however fast
  the mouse went, and it can be tested with numbers.

## From an optimizer's cubes to a body (2026-12-24, Shape Optimization and Generative Design)

`voxel_body_core.py` makes the smooth surface, `voxel_solid.py` the solid and the form. What made bodies fail, and how it was found:

- **"Valid" says little.** OpenCASCADE called every failed body valid. What decides is what is done with the body next: a trial mesh
  at the sizes of the strength check. An element that is nearly flat (`voxel_solid.worst_element`, under 0.001) gives a false peak
  of stress, or no result.
- **Gmsh's Netgen pass (`Mesh.OptimizeNetgen=1`) takes most flat elements away**, 0.0001 to 0.007 on one body. Now and then Gmsh
  ends inside it: try 0.85 of the size, then without the pass, before the body gets the blame.
- **Strips.** A face whose outline nearly touches itself has no short edge and no small area, so a check of those two passes
  it (`voxel_solid._strips`). Some came in with the part: a rounding that began 0.05 mm before the side of the allowed space.
- **A seam can look like a crossing.** Where two curved faces join smoothly, the flat triangles that stand for them scratch one
  another by thousandths of a mm, at one fineness and not at the next. Look where the crossing is and how deep, before believing it.
- **Rounding makes a flat top uneven.** Corners a billionth off a plane of the grid read as a hole in a closed body
  (`voxelize_core._on_planes`).
- **Smoothing eats thin ribs, and the volume can still be right.** Count what hangs together and what goes through
  (`Work.against_density`) and hold it against the cubes. Thickness is the biggest ball that fits, not the deepest place near by.
- **Measure a distance both ways.** From the form's surface to the body's alone, a web that is gone or a hole that filled up does
  not show: every point the form does have is near. (`voxel_solid._far_off` is run in both directions.)
- **A mesh with straight edges has another volume than the body.** Round holes become polygons: 0.7 and 1.2 % too much on two
  bodies. With curved elements, the strength check's default, 0.005 and 0.009 %. A test that compares volumes needs the curved ones
  (`voxel_body_check.curved_volume`); a study that meshes again with straight sides says so in its notes.
- **Inside creases give no settled stress.** Where flat facets meet at an inside corner the stress goes on rising as the mesh gets
  finer, faster the sharper the corner. Marching cubes leaves hundreds of them over 10 degrees; smaller facets make more, not fewer.
- **A ramp in the cubes does not round the corners at kept bodies** (tried 2026-12-24, half a cube and one cube long, three bodies).
  Rim over 45 degrees, in mm, without / half / one: 94/87/92, 90/84/60, 106/102/110. The exact cut comes after it, and one body
  got sharper. A rounding of the finished solid is untried. Compare lengths, not numbers of corners: those follow the facet size.
- **A smooth curve through numbers that jump swings.** A body that cannot get as light as asked was pushed in as far as allowed; there
  the depth went from +0.2 to -1.6 from one cube to the next, and the cubic refinement made slits 0.02 cubes wide in a rib that was
  solid in the study (12 openings by the Euler number where the study had 8). Facets on the two sides of such a slit go through one
  another: "it goes through itself". `Work.calmer` holds each refined value between its neighbours and hardly pushes (the body stays a few % heavier, and says so); it is used only
  for a body that would be refused, so no other body changes. `pins.py` in the set counts such openings.
- **A form with only one cage to try is a sign of those pinholes**, not of a filter that is too strict: round a sound body nearly
  every grid of cubes gives the right number of holes.
- **Fix the cause once, then judge the whole set.** Three changes that mended one body each broke another. Only the set showed it.

**Steep inside corners of the skin** (2026-12-24; `Work._fillets`, `FILLET` cubes, 0 = off):

- **Count only what stands in the body.** The first count said the simplification made them (31 mm before, 249 after). Nearly all of those
  lay hidden inside volumes to keep. Counted properly the smooth surface has them already (free2: 335 mm over 40 degrees), and the
  simplification takes some away.
- **Filled up to a ball before the simplification**, against volumes to keep too; less deep where the filling would shut an opening. Skin
  to skin on two finished solids: 233 to 78 mm and 20 to 5 mm. Skin to a volume to keep hardly changes with a ball of any size:
  `coarse` pushes the skin half a cube into such a face, so its last facet drops in steeply. `INTO` = 0.15 helps there.
- **The facets decide too.** Two facets a cube wide turn 46 degrees where the smooth surface turns 29.
- **Fewer steep corners is not the same as stronger.** All four bodies tried lost over 40 % of their steep skin corners; for its weight
  one came out 3.5 times as strong, two the same within 1 %, one 10.8 % weaker, and one lost its form. Only a body that fails in such a
  corner gains. It stays off; the table and the next step: `tracks/next-generative.md`, "Missing".
- **Write down the rule for "in" before the numbers arrive.** The first number (3.5 times) alone would have put it in.
- **A flat element in the trial mesh is not always a needle.** On one body a single spot had it, where the skin crosses an edge of the
  original, and mending needles elsewhere used up all the tries. Now another facet size has its turn (`_sizes`). On that
  very body the second size came out flat too: a second chance, no cure. The spot itself has to go.

**The set** (branch `next/gen-b-set`, test data, never merged) holds the inputs of 41 real optimizer results and four programs.
FREECAD is the unpacked FreeCAD's folder with `AppRun`; `-j` the number at once; an interrupted run goes on where it stopped:

    ./run.sh <checkout> <new out folder> -j 3 [name ...]                    the solids: seven criteria each
    SCRIPT=forms.py ./run.sh <checkout> <new out folder> -j 3 [name ...]    the forms: right, refused in words, or wrong
    SCRIPT=bytes.py ./run.sh <checkout> <new out folder> -j 3 [name ...]    the old search for touching triangles against the new one
                                                                            (needs a checkout from before e3943611f15, such as fca1ffda318)
    SCRIPT=pins.py ./run.sh <checkout> <out folder of the solids>           openings under half a cube in the finished solids

Run it after every change of those files. A body that newly fails somewhere goes into `bodies/` as another one. The judge measures
thickness and meshes on its own; "clean" and "ribs" use the code's own checks, so an error in those two would not show.

**Time**: measure first. My guess (the crossing check) was half a second of 87; the real cause was the search for triangles whose
boxes meet, in `mesh_boolean_core.py`, 298 of 560 seconds, only on parts with big flat faces beside fine curved ones.
A second real case, 52,154 triangles with 446,359 pairs, went from 30 seconds to 1 with the same pairs in the same order.

## Saying "strong enough", and a night of many helpers (2026-12-24, `next/generative`)

A stress check that says green has to be right. What wrongly said green, and what found it:

- **Two meshes that agree can both be too coarse.** 2.91 and 2.88, then 2.21 and 0.90. Ask how long the elements are for the face they
  lie on, not only whether the number still moves. A sharp inside corner has no final stress at all: say so, suggest a fillet, and never
  call a narrow pass there green.
- **Leave out no place without proof.** The edge of a held face, the ends of a crease, a hole that a crease runs into, a crease below the
  highest place: each one left out hid a part that was too weak. What is left out must be shown harmless in its own test.
- **A factor measured on one kind of shape holds for that kind.** Notches and L corners gave 1.7; holes with four and five flat sides
  needed 2.2. Collect every kind a real body can have first, then choose once, the worst case deciding. Tell the bad number first.
- **An estimate that one design confirms proves nothing.** The heat across a gap thinner than a cell looked safe on one box; the reviewer
  built another and it was 17 degrees over its limit. "Not judged" is an answer.
- **Judge by what came out, not by what was asked.** The search asked for 40 g, got the same 45 g body again and spent a quarter of an
  hour on it. Compare bodies, then decide.
- **Keep a check's whole answer** when it is judged again later (`shape_study_core.kept`). A list of the needed parts forgot the reason
  for an amber, and changing a limit made it green.
- **A key must not depend on how a body is drawn.** OpenCASCADE's `BoundBox` is measured on the display mesh: a ring of 18.000 mm is
  17.994 once drawn and 18.000 again after reopening. `shape.copy(True, False)` has none. Box-shaped tests never show it.
- **`hashCode()` is a memory address**, so it cannot key a cache of shapes.
- **The first mesh reads low**: up to 14 % under the known stress on round bars, never more than about 1 % on the second. One mesh alone
  counts only when the part holds far more than asked.
- **Looking triangles up by their middle misses the long ones**, whose middle is far away though they lie on the very edge: means were off
  by -16 to +13 %. Give every triangle its own size and reach, and cut splinters in two.
- **What a rule looked at and what it leaves out must be the same place.** Nodes under a crease were left out because "the crease stands for
  them", though its mean never reached them. Count what nobody looked at, on real bodies, and print the highest of it.
- **Two free skins and round faces make corners as well**: a rule for "one flat face" and one for "both drawn" left the third case open,
  green at 1.54 where finer meshes went to 1.05. List all pairs of kinds of face, then write the rules.

About tests:

- **A test that sets the flag by hand** hides that the real code never sets it (`only_thin`: the rule was in, and did nothing).
  At least one test goes the whole way.
- **A new test must fail on the old code.** Run it there once.
- Search a log for `BAD`, `FAIL`, `ERROR` and `Traceback` together: one word alone turned "19 of 21" into "all passed".
- **A method written twice under one name**: Python keeps the last one and says nothing. A mend did that to the check, and 53 of 53 checks
  of one part were green, because none of them went there (`test_defined_once` finds it now). Run the parts that USE the changed file.
- **A skipped test proves nothing**: the unit tests of the smooth body were all skipped here, as the system's Python has no SciPy. Read
  "skipped=" and run them with FreeCAD's own Python.
- A time limit in a test is read from a clock and has room for a slow machine; a wait counts nobody else's temporary folders.
- **A reviewer who tries to build a wrong green** found in 40 minutes what the makers' own tests had not. Give the reviewer the code and
  the question, not the maker's reasons, and let them look again after each repair.

About many helpers:

- Read what a merge printed before the commit and the push. Conflict markers went out once. The script stops at a conflict, searches for
  markers, makes the AI pages and runs the quick tests before it pushes.
- One queue for everything heavy; the big parts go to cloud machines that keep every body they make, so that a new rule can judge the
  same bodies again in minutes, not hours.

## Building for the Quest (Android) (2026-12-14)

The full port is in `docs/superpowers/plans/2026-12-14-quest-native.md` and
`docs/fission180/quest-native/`. What cost time, so the next session does not pay it again:

- **In Quest mode Qt does not see open pop-ups.** Every window is off the screen
  (WA_DontShowOnScreen), and Qt 6.8 reports a pop-up as open only when its window is on a
  screen: `QApplication.activePopupWidget()` is always None there. Code that relied on it was
  blind: each A press opened one more radial menu over the last (Luca's Quest, 2026-12-21).
  Ask `vr_pointer.open_popup()` (it falls back on the newest visible off-screen pop-up), and
  test pop-up handling in Quest mode (`quest_mode_check.sh`), not only on the PC.
- **`QWidget.grab()` ignores a window's mask.** VR's pictures of windows (vr_panels
  MirrorPanel) showed the radial menu's whole rectangle; MirrorPanel.picture() now clears what
  is outside the mask.

- **The APK takes Fission's Python from FreeCAD's Android install, not from the source.** Only
  `tools/fission180/android/freecad/build.sh gui install` refreshes `freecad-install/Mod/Fission180`;
  five phone APKs were built without it and shipped an older Fission (no flat mode) while every
  sandbox check passed (they test the source). `build_apk.sh` now refuses an install whose Fission
  files differ from the source. After any change to `src/Mod/Fission180`: `build.sh gui install`,
  then `build_apk.sh`.
- **On a real phone, get a bug report** (Developer options > Take bug report): its "VM TRACES JUST
  NOW" has every thread's native stack (FreeCAD idle in `runApplication` = started fine), and its
  system log keeps the app's lines when the main buffer has wrapped.
- **Desktop OpenGL names must never reach Android's own GL.** gl4es is built to export only
  `f180_` names and every GL-calling file is compiled with `-include f180_gl_names.h`; the gate is
  `llvm-nm -D --undefined-only` showing no plain `gl*`/`glX*`/`glu*` (gl4es-proof.md). A texture
  gl4es did not create (OpenXR's eye images) is attached with the REAL `glFramebufferTexture2D`.
- **Android's libc++ compares C++ types by address.** A library loaded as its own `dlopen` root
  (every Python import of a FreeCAD module) keeps its own copy of header-only typeinfo, so a cast or
  a `catch` across libraries silently misses. The APK loads FreeCAD in two planned load groups
  (fission-apk.md); prove it under qemu, never assume.
- **A library Qt also carries (FreeType) needs a symbol version** (`f180_freetype.map`), or our
  libraries can bind to Qt's copy.
- **Only `lib*.so` files are installed from an APK's `lib/` folder in a RELEASE build**; a debug
  build hides misnamed libraries. Test release builds.
- **Qt for Android packaging needs platform android-34**; PySide6's Android wheels target API 34
  (minSdk 34). download.qt.io sends files to a mirror: allow `qt.mirror.constant.com`.
- **There is an Android C library here**: `qemu-aarch64` + Android 10's `linker64` and bionic (the
  Python build's qemu root) run the APK's own FreeCAD; the closest to a headset this sandbox has.
- **The APK signing key is one key, forever.** (2026-12-14) The first build made
  `.fission180-cache/android/keys/fission180-debug.keystore` (+ `fission180-debug.pass`) inside a
  container that is thrown away, and `build_apk.sh` would have quietly made a NEW key when it was
  missing. Android refuses an update signed with another key; the only way past is an uninstall,
  which deletes Luca's settings, recovery copies and the designs in the app's own folder. Luca keeps
  the copy (sent 2026-12-14); a new container needs him to hand both files back. The certificate's
  SHA-256 is `c8a9a1ef9e4ed2e4c9a036318223feaf745ef72cac41dfa02feca83bcdf3b1e8`. `build_apk.sh` now
  stops before building when either file is missing or is another key (`signing_key.sh`);
  `F180_NEW_SIGNING_KEY=1` only on purpose. Never commit the key, never sign a Quest build with any
  other.
- **Backporting one upstream fix: read its commit message and find its companions first.**
  (2026-12-14) Taps landing in the wrong place in Qt 6.8.3's menus and dialogs looked like a
  one-line fix in Qt's Android plugin (Qt 6.9.1, `1bf44cc7`, `touchAdd()`). Its sister commit of the
  same day and the same bug numbers (`141f0611`) deletes a line in Qt's Java `QtWindow.onTouchEvent`
  that already adds the window's position; with 6.8.3's Java unchanged, the plugin line alone would
  have moved every tap by the window's position twice again. Check the other side (`javap -c` on the
  kit's `jar/Qt6Android.jar` shows what actually ships) and list the commits between the two tags:
  `git clone --bare --filter=blob:none --shallow-exclude=v6.9.0 --branch v6.9.1
  https://github.com/qt/qtbase` works here (GitHub's API is refused for qt/qtbase).
  `deps/qt-android-plugin/touch-mapping.patch` is the result.
- **The pretend Quest and phone lay dialog buttons out this PC's way; the Quest's Qt does it
  Android's way.** (2026-12-15) Luca on the Quest: Enter in the Save window "just closes the save
  menu and it doesn't save it", although the Quest journey's QJ9 (VR keyboard, Enter, saved) passed.
  Qt never recorded Save as the dialog's default (why, and `dialog_enter.enter_button`: "A
  dialog's Enter button" under Changing files), and the dialog's own pick, the first auto-default
  button in the tab order, is Save in Windows' and KDE's order (the sandbox's, the pretend
  devices') but Cancel in Android's. `versions_input.use_button_layout` plays every order (Qt's
  style sheet property `button-layout`); the Quest journey and the flat mode check play
  Android's. A device-only bug that the pretend headset cannot show: look for what the device's
  Qt platform answers differently (its theme's hints: button order, fonts, styles), not only for
  timing.
- **A picture wrong only on the headset: draw the same Coin scene through the Linux gl4es first,
  for many frames, with what changes in VR.** (2026-12-15) The Quest drew VR's controllers as huge
  dark polygons, then without housings; desktop OpenGL drew them fine. The quest spike's
  `render_check_gl4es` (`.fission180-cache/quest-spike/build/linux/spike`) on the controllers
  exported to `.iv` (`vr_controller.make` + `SoWriteAction` in `freecadcmd`) showed it in minutes;
  a first picture is not enough (Coin builds its render caches, OpenGL display lists, only after a
  few unchanged frames). Switches that split it: `COIN_AUTO_CACHING=0`, `COIN_VERTEX_ARRAYS=0` (Coin)
  and `LIBGL_USEVBO=0` (gl4es) each hid it. The cause was gl4es copying a called display list with
  its real buffers and deleting them with the caller (`quest_spike/patches/gl4es-calllist-vbo.patch`);
  a trace in a scratch copy of gl4es (14 s build) found it. A list that calls a list is what Coin's
  nested separators make, so any VR scene part that stays still while its neighbours change hits it.
- **A box ("tofu") on Android that the PC draws: look at what Qt's font list makes of
  /system/fonts, not at what Android shows.** (2026-12-15) The backspace key's ⌫ and the
  ribbon's ▾ were boxes on phones. Android 14 has them, in NotoSansSymbols-Regular-Subsetted.ttf,
  but NotoSansSymbols-Regular-Subsetted2.ttf has the same family and style ("Noto Sans Symbols",
  Regular): Android keeps both (fonts.xml), Qt keeps one font per family and style, the file read
  last, which has none of them. Fission now brings its own symbol fonts and puts them in Qt's
  Android fallback lists (`fission180/android_fonts_core.py`; QT_ANDROID_FONTS, since PySide6 6.8.3
  has no setApplicationFallbackFontFamilies). A fontconfig test on Linux cannot show this (its
  fallback is another algorithm, and the GUI tests' fonts are DejaVu only):
  `tools/fission180/android/android_fonts_check.sh` runs Qt's own Android font database (compiled
  from the Android build's qtbase source into a small Linux platform) on a copy of Android 14's
  /system/fonts. A new symbol in Fission needs a glyph in fission180/fonts
  (test_android_fonts_core fails otherwise).
- **A step that hands on a shape without element names (`shape.ElementMapSize == 0`) makes FreeCAD keep
  every later pick on it by number alone.** (2026-12-22) Nothing is marked lost ("?Edge12"), so nothing that
  looks for lost picks sees it. Which steps do: open the designs and count
  (threads, coils, lofts, sweeps, some fillets, Delete Face, some extrudes). A shape without names whose next
  rebuild has them (a fillet that took another way) also gives every step after it new names.
- **FreeCAD solves every sketch a cancelled command changed again at the end of the next Undo or Redo,
  whatever that one undoes, and leaves it touched** (`PendingTransactionUpdate` is set by an abort too and
  only cleared there). (2026-12-22) To see what an Undo really changes: a document observer that writes each
  `slotChangedObject` with `doc.Transacting` to a file (FreeCAD's own prints cut long lines).
- **A test that watches something play watches it frame by frame on a clock of its own**
  (`Fission180Tests/gui/film.py`), not for a number of seconds: a loaded machine draws three frames in them.

- **A failed `cd` before a `git merge` merges somewhere else** (2026-12-22): `git worktree add` had failed, the
  `cd` into it failed too, and two merges ran on the local `develop` instead (taken back with
  `git reset --keep`, nothing was pushed). In every script: `cd X || exit 1` before any git command.
- **Recording every AI example takes about 20 minutes on a loaded machine**: a time limit of 400 s ended it
  without a word. It is done when the log has "docs summary".
- **Numbers hang on the processor.** numpy's OpenBLAS picks other routines for each kind of processor, so a solver can
  take another way on Luca's PC than on GitHub's machines (Curvature in a 3D sketch, 2026-12-22: wrong on "Haswell" and
  "Zen", which is most home PCs; right on the test machines). `OPENBLAS_CORETYPE=Haswell` in front of a test runs it as
  such a PC would. A check should ask that what is *stored* meets the rules, not only what the next recompute finds.
- **Our own builds have other program names** (`Fission180Cmd`, not `freecadcmd`): a test that looks for a running
  program by name must know both (hang_check, 2026-12-22).
- **FreeCAD runs an add-on's `InitGui.py` so that its functions do not see the file's own imports**: import inside the
  function. An `except: pass` around it hides that (hang_check's first helper did nothing, 2026-12-23).
- **"None" is not "the same as before".** The MCP server waited until the window was *another* one; no window at all
  counted as the old one, and 1 call in 90 reached the new window before it had taken over. A rare failure in a loop of
  runs (`hang_check.py --window`, three at a time) with `faulthandler.register(SIGUSR1)` in the program under test shows
  where every thread is; without that this one would have been called flaky.
- **A fault that comes one time in eight can be memory nobody set** (2026-12-23). FreeCAD's sketch axes are two lines of
  two points, but the node had one point until the desktop's camera moved, which it never does in VR: Coin drew and
  picked the lines through the bytes after it. When those ran a line up the upright axis, clicks on it went to the
  origin. Load, seeds and mouse events were ruled out one by one for hours; what found it was writing down **what the
  program itself held at that moment** (what was lit, the lines' ends) in the failing check's detail, and comparing a
  good round with a bad one. Record state first, guess second. The check then puts the bad bytes in on purpose.
- **"N frames later" is a fixed wait too**: Extrude reads a click 30 ms after it, four VR frames can be shorter.
- **The finished program has parts the add-on on a plain FreeCAD does not** (the VR module), so its window tests can go
  red where the ones of a push are green: "no headset found" is the right answer on GitHub's machine
  (`harness.NO_HEADSET`). To try that here: copy `Fission180XR.so` (made by `xr_check.sh`) into `src/Mod/Fission180/`, run
  the scenario, take it out again.
- **Some of FreeCAD's files end their lines with CRLF** (2026-12-23): a script that reads such a file as text and writes it
  back changes every line (`git diff --stat` showed 2,468 for a fix of 6), and the next FreeCAD merge would conflict all
  over it. Look at `git diff --stat` after editing one; `open(p, newline="")` keeps the endings.

## The renderer, Cycles 5.3 (2026-12-23, track F)

- **A license on the front page is not the license of every file.** Cycles is Apache-2.0, but four header files in it
  said GPL. `build_renderer.py` now reads every source file it compiles and stops at a GPL notice; do the same for the
  next library that is built from source.
- **Its scene file takes a wrong word without a complaint**: `camera_type="orthographic"` gave a perspective picture (the
  word is `orthograph`), `extension="extend"` repeated a decal's picture (the word is `clamp`), a picture without
  `colorspace="__builtin_srgb"` is read as linear light (pale colors). So a new setting is only done when a number in the
  picture shows it.
- **The Windows installer names every folder it installs** (`package/WindowsInstaller/setup/install.nsh`): a new folder in
  the bundle is in the portable build and not in the installed program until it is named there too (2026-12-23, found by reading).
- **A program from outside gets bare file names** and its folder as the working folder: on Windows many (Cycles too) read their
  command line in the old code page and open files as UTF-8, so a path with an umlaut fails.
- **Its shadow floor** (`is_shadow_catcher`) needs three things: the light of the background named as a light of its own (or a
  sun gives specks), our patch (or a scene file's lamps leave no shadow on it), and the environment laid behind the picture by us (Cycles'
  own mixing draws a dark line round every body).
- `[skip ci]` in the last commit of a push keeps every workflow quiet, also one with `paths`; `workflow_dispatch` works
  only for a workflow that is on `develop`. A push that starts one workflow of a branch starts **Fission 180 tests** as
  well: cancel that run when it is not wanted.
- A test that needs a folder that does not exist makes the name itself: `/nowhere/at` did exist on the sandbox.
- **Code that works on triangle meshes is tested on real CAD bodies** (2026-12-23, lattices): FreeCAD's mesher leaves
  gaps, doubled edges and crossings at fillets and threads that a box or a ball never shows. Every such tool needs a few
  random parts with fillets, holes and thin walls, and a count of open and doubled edges after it.
- **Random tables against fresh designs** (2026-12-23, configurations): switch a design through random rows in random order
  and compare each with a new design made with those values. It found what hand-written tests did not.
- **"Edge3" put back on another shape is silently another edge.** Store a pick by what it is (its place, its neighbours),
  and find it again; never write the old index back.
- **Without a window a change of visibility opens no undo step**, so a tool that only hides something cannot be undone in
  a headless run unless it opens the step itself.
- **A camera with perspective is fitted with depth counted**: what is nearer looks larger, so fitting the outline as seen
  from far away cuts off the nearest corner (2026-12-23, Render: found by looking at the picture, no test saw it).
- **Measure a live picture at the size people have it** (2026-12-23, track F2): In-canvas Render answered in 0.4 seconds in
  the 240 x 180 test and in 15 seconds in a real window. Cleaning (the denoiser at "high") took two thirds of that: 14 s for 1.3
  million pixels against 3.5 s at "fast".
- **Cycles' units, found by measuring** (same day; `render_light.lamp_text` has them): an area light that is not normalized shines
  with strength / pi, a spot with strength / (4 pi) as intensity; an orthographic camera's lens opening is in halves of the picture, not in the
  scene's length; a panorama camera that is not turned takes its directions as the map has them. Its relief (bump) is some
  per cent darker than the cosine law.
- Rays that miss a lamp at the pole of the sky map give wild pixels: light a test from the side, never from exactly above.
- **CalculiX leaves out every buckling factor below 1 without a word**, exactly the dangerous ones (2026-12-23). Fission 180
  solves in two steps for that reason (`dev/tracks/e.md` on track E). A solver's silence is not a "fine": test the case that must fail.
- **Two exact volumes of one solid can differ by some billionths** when its faces were trimmed anew (2026-12-23). "Did this
  step take anything away" needs FreeCAD's own `Volume` of both, which is the same to the last digit: `shape_checks.grown`.
- **A changed function whose callers sit under a silent `except` fails without a word**: search the whole module and the
  tests for its name, not only the files you had in mind (`form_lines._normals`, 2026-12-23: Extrude went to the bottom).
- **Faces keep their geometry through a boolean, not their identity**: `body.Shape` is a copy, so `isSame` says no. Know
  a face by its numbers (`face_facts.print_of`), and leave tolerances out: a boolean widens those far from the cut.
- **`Part.getShape(body, "Face3")` leaves out where the component stands** (2026-12-23): right at the origin, wrong in every
  component that was moved. Put `mesh.container_placement(obj)` in front, and test a picked face in a moved, turned component.
- **Two branches that each add an argument to the same function merge without a conflict and call it wrongly**: a value given by
  its place lands in the other branch's new argument (`lattice_core.estimate`). Give new arguments by name, and search the calls after a merge.
- **`doc.UndoMode = 0` empties the undo list**, not only stops it, and **FreeCAD first tells of a NEW design being activated when one
  comes back to it from another** (2026-12-23): what ran "once after opening" with Undo off would have wiped every step made so far.
  Switch it off only where the list is empty, and test with two designs open.
- **A test job near its time limit cuts off what comes last without saying so**: the job is "cancelled", not red. Look at the minutes of
  every part when many tests were added. Side by side, give CalculiX one processor each (`OMP_NUM_THREADS=1`).
- **";:D1f2" in a FreeCAD element name is a random number** (`ElementMap.cpp`, `renameDuplicateElement`): two runs of the same design
  give other names. Never compare it (`lineage._TWIN`). A test that fails one time in ten: run it 40 times, eight at once, and write
  down what it saw in every run; the difference between a good and a bad one says it.
- **Luca's server runs twelve test files at a time**: a limit in seconds is read with `work_clock`, and what needs the machine to itself says
  `ALONE = True`.
- **Electronics, 2026-12-24** (the reports: `dev/tracks/electronics*.md`):
  - *An Undo's follow-up ran only while the timeline was on the screen*: `timeline_ui.hold` stopped its watcher, so steps stayed "touched",
    FreeCAD wrote that into the file, and the design counted as changed as soon as it was opened. The other
    workspaces and a hidden timeline did the same: now it watches whenever a design is open (`TimelineWidget.away`, `undo_in_workspaces`).
    To find such a thing: `unzip -p x.FCStd Document.xml | grep 'Touched="1"'`.
  - *Walk the whole way yourself, once, as a person would* (`elec_long_walk`). Thousands of green tests of the single steps had not seen
    four faults that lay between them.
  - *A helper who did not write the code finds other things*: two reviews ("nobody loses work", "is the made board right?") found about
    35 faults, crashes among them, in code whose own tests were green. Give each one question, not a list of files.
  - `kicad-cli sch upgrade` damages designs: never use what it wrote as the truth. `drc --refill-zones` can hang.
  - Judge an autorouter without a tight limit in seconds: on a busy machine it gives up earlier and looks worse than it is.
  - A picture taken in a test says more with a check for widgets lying over one another (`gui/overlaps.py`): text over text after a change of the look.
  - A Qt widget's method must not be called `connect`, `update` or `size`; `try/except` round a start hides a wrong name (`test_unknown_names` finds it).
  - Side by side in one clone: every helper its own worktree and its own scratch folder, no `git fetch` (the clone is shallow), places for the heavy
    tests (`tools/fission180/ecad/slot.sh`), one script that joins, tests and pushes (`deliver.sh`). A place is held by the script, not by what it started.
  - An observer that touches a view while a file is being read crashes FreeCAD: look at `Document.Restoring` first, and watch finished objects only.
- **Volume, area, box and middle do not tell a shape** (2026-12-24): two holes moved apart, or a ring of holes turned, keep all four,
  and a study went on showing 2.45 where 1.62 was right; toolpaths, linked parts and drawings had the same hole. Anything kept
  for later that depends on a shape asks `shape_print.marks(shape)`. Test it with a change that keeps the part's size.
- **`shape.BoundBox` is the box of the triangles a shape is drawn with** (2026-12-24): a ring 18 mm across is 17.95 x 17.98 on the
  screen, another size with another detail; a free-form part not drawn yet has the box of its control points, up to half as large
  again. Whatever is kept or compared takes `shape_box.plain(shape)`, a size the user or a mesher gets `shape_box.exact(shape)`. To
  test it: work the value out, draw the shape (`MeshPart.meshFromShape`), work it out again (`shape_box_check.py`).
- **When the way a kept value is made changes, what users saved must stay right**: mark the new value, and accept an unmarked one if one of
  the old ways gives it now (`shape_box.was_right`). Test it with files that the released versions themselves saved.
- **A design has its file's name before the file is there** (`design_save._name_it`, then the copying, with the window's events running):
  what looks at `doc.FileName` from a timer or a thread asks `design_save.STATE` first, and looks again if a save began meanwhile.
  "It is flaky" was a window that a person with a NAS would have seen (`save_looked_over`, 2026-12-24).
- **`run_tests.sh` runs the unit tests side by side in ONE profile**: what a test puts there (a material, a setting) is seen by the others
  and by what runs after. Give it a name of its own (process id) and take it away at the end.
- **Look whether a file's name is free before writing a new one**: `cat > new_test.py` wrote over an old test of the same name;
  `git status` said "M", not "??" (2026-12-24).
- **Before a commit is locked for a release, run ALL unit tests that need no FreeCAD**: `python3 tools/fission180/unit_parallel.py --jobs 4`,
  under four minutes. A chosen few were green, and a module that brought numpy in at FreeCAD's start (`Init.py`) broke a test that loads the
  modules anew: 13 minutes into the final build (2026-12-24). What `Init.py` imports keeps its own imports inside its functions.
- **Run the tests the way GitHub does, not only with `pytest`** (2026-12-24): the project's runner used unittest, which passes over plain
  `def test_...()` functions; 43 files of the Electronics workspace (1,616 tests) were green with pytest on their branch and would all have
  been red ("ran no test") on `develop`. `unit_parallel.py` runs such files with pytest now, and `gui_env.sh --install` brings it (`windows_unit.py` too).
- **Qt takes one application per run, and the first one decides** (2026-12-24): without a window a drawing started a `QCoreApplication` (events
  only), and the AI's pictures of a circuit then had no fonts until the end. Whoever needs Qt without a window asks `compat.running_qt()`.
  Each tool was green alone; only the run of ALL tools one after the other (`run_tests.sh --only headless`) showed it: run it after a merge.
- **The order in which FreeCAD tells observers of an Undo is the order they were added in, and that changes** (2026-12-24): the timeline
  now watches from the start, so it built the design again between the two steps of one Ctrl+Z, and FreeCAD deletes nothing while it builds
  ("Cannot delete ... while recomputing"): the chamfer stayed in the design, red. What needs an order says so (`undo_groups.unfinished`).
- **A new workspace asks what the headset and the phone do with it** (`quest_shell_core`: `LEFT_OUT_WORKSPACES`, `PHONE`), and
  `tools/fission180/android/quest_mode_check.sh` (three minutes here) says whether it was forgotten.
- **"The app has settled" knows the browser's and the timeline's clock, not every panel's**: the Pre-check light looks at the design on a
  clock of its own (0.5 s), so a test read it before its turn, once in many runs (2026-12-24). `simsetup_steps.light()` waits for it now.
  To prove such a race, set the clock to the worst moment on purpose (`timer.start(700)` just before the click): it fails every time.
- **Two pictures in one test step show the same thing**: `h.shot` right after a change in the same step photographs the view as it was.
  One step for the change, one for the picture (2026-12-24: five settings of the drawing looked like three).
- **A highlight that runs in jags is a coarse drawing, not a bad surface**: the light is worked out at the triangles' corners only.
  What helps is the distance to the true surface (`Deviation`), not the angle: 0.05 % for a form (`display_detail.FORMS`).
- **What opening a design changes must not count as a change**: look at `Modified` and `UndoNames` in a test with a file that the last
  release would have saved (`form_reopened`). Setting it on opening is needed too: `bodies_gui.sync` runs at the first change only.
- **TechDraw's sheet holds the point under the pointer when its view changes its size** (`AnchorUnderMouse`): what is seen after an
  opening then depends on where the pointer was, and a test whose menu is one row longer turns red. `drawing_ui._keep_middle`
  (2026-12-24). A test that fails on one branch only can still be showing a fault that every user has.
- **How long a patch takes now** (6.0.1, 2026-12-24): full tests 1 h to 1 h 25, then the release run 1 h 15 to 1 h 55: its Linux part tests
  the finished program again, and GitHub's machines differ by almost a factor of two (that part may take 150 minutes at most). A
  background watch here ends after two hours; the run on GitHub goes on without it.
- **Two machines that disagree are a finding, not a nuisance** (2026-12-24): the same optimized bar passed on Linux (3.76) and failed on
  Windows (2.92, 3 wanted). Not the machine: the meshes differed, a pass on one mesh was believed from 1.25 times what was wanted, and Windows
  was right. The limit is 2.0 now. Moving the test's number would have shipped a wrong "strong enough".
- **A remembered shape of a scratch design lives as long as the session** (2026-12-24): three small caches (24 shapes, 500 bodies, 8 shapes)
  held every body the strength check had looked at, 0.3 GB each. Who closes a scratch design empties what was remembered of it
  (`refind.forget_since`, `simulation.forget_shapes`). To find such a thing: solve the same body five times and empty the caches one by one.
- **After a merge, compare the arguments of shared functions, not only the text** (2026-12-24): `simulation_studies_core.refused_item` had got a
  fourth argument on one branch, two modules answered it with three on another; git saw no conflict, and Electronics Cooling's dialog did not
  open. `test_simulation_own` compares them now.

## A big importer made by several helpers (2026-12-24, Partdown)

- **Run the whole real design on the joined state early.** Three branches were each green on their own made-up designs; joined, one
  shape of the real one could not be made any more, and a tube's path crashed. Join every few hours, then all checks and the real design.
- **A round that starts on its own seam** (a closed edge of curves) leaves a slit or fails in OpenCASCADE: `blend_seam.py` moves the seam
  to a corner first. A size that "almost" works is a sign of this, not of a round that is too large.
- **`removeSplitter` can ruin a good solid:** call `merge_faces.refined` / `merge_faces.splitter`, which compare before and after
  (`test_no_raw_removesplitter.py`).
- **A constraint's name with a dot loses its formula when the file is opened** (`Constraints.a.width` is read as a path): names of
  dimensions are letters, digits and `_`.
- **Opening a design must compute nothing.** Setting a colour, a material or a property on opening marks the step as changed, and one changed
  step at the root works out all that stand on it. Look at `State` of every object right after the opening, and at what a
  document observer's `slotRecomputedObject` says; give back "not changed" (`purgeTouched`) where nothing did change.
- **A step that fails in the recompute, not in the call that makes it, must be taken out too** (2026-12-28): `Part_.step` only took back
  what a maker had made when it raised, so a red step stayed in a hidden body and every change tried it again. The import then
  compared the finished shape that stood in for the part, and that matched.
- **Two solids that touch along a line can be a body that nothing can be joined to** ("Null shape", also with a tolerance). Try it with a
  block far away (`partdown/touching.py`); a thousandth of a millimetre of overlap cures it.
- **Areas that touch are one outline** (2027-01-01): a step noted each of its sketch areas by itself. One that vanished under a changed size never came back, and a
  shape that grew over an edge kept one piece of itself. `sketch_area_id._plan` now notes what was picked and the outline the areas make together. Only
  parts made by hand showed it: the tools take the whole sketch. And a Shell that refuses may stand on a wrong step before it: look at the volumes of
  the steps before looking at the Shell.
- **A sketch area that FreeCAD marks `?InternalFace2` on opening** is found again by `sketch_area_id.heal`: before anything is computed,
  or the step fails and stays red.
- **A progress window costs a drawing of the whole 3D view each time it is looked at.** Long work holds the view and the panels still
  (`setUpdatesEnabled(False)`, `doc_epoch.hold()`) and looks at its window only as often as that is cheap (`partdown_ui._progress`).
- **What makes an Undo slow is said by `FISSION180_UNDO_DEBUG=1`** ("after Undo / Redo, … rebuilt: Joint018 has no shape to put back"). One
  object that `undo_fast` cannot vouch for makes it build the whole design again. An object whose result is all in its own values
  (a joint, a ground, a component) belongs in `VALUE_ONLY` / `VALUE_ONLY_TYPES`.
- **Look at a picture of the result, not only at its numbers.** All 39 bodies agreed to a hundredth of a percent while the hidden cutting
  shapes lay over them on the screen: `opened_look` switched on every body of a design saved without a window. What
  the file says is hidden is read from its `Document.xml` (`opened_look.hidden_in`), before FreeCAD's restore changes it.
- **What a headless import leaves visible is what the person sees:** used sketches, tools and helper origins are hidden by whoever makes
  them; without a window nothing does it by itself (`ai/headless_look.py`).
- **Git gives text fixtures Windows line ends on Windows,** and so do people's editors. To see it here: copy `src/Mod/Fission180`, run
  `sed -i 's/$/\r/'` over the copied fixtures and run the tests there.
- **Two runs of one private check at a time need two names:** a short run wrote over the log of a long one.
- **Before a push to the public repository compare what the branch adds with the private files** (runs of words, names, numbers), and
  the comments too: example names slip into docstrings.
- **The kernel changes the shapes it is given.** Where corners of two steps nearly meet, a boolean raises their tolerance in place, and those
  corners are the sketch's own: a design built again and again got looser each time, until a later step's faces were merged wrongly and
  what followed went red (found after a Redo, there in plain FreeCAD too). `sketch_tolerance.py` starts each compute from exact
  sketches. To see such a thing, compare `Shape.getTolerance(1)` of every step after each rebuild, not only volumes and `isValid()`.
- **`slotBeforeRecomputeDocument` comes only with a window** (Gui::Document sets the hook that tells it). What must happen without one
  needs `slotRecomputedDocument`, or a call from the command.
- **After an Undo nobody may recompute before the timeline has looked** (`undo_fast.unsettled`): FreeCAD leaves what it put back marked
  as changed, and any other watcher's recompute builds all of it again though every shape is right.
- **While the window's thread is in one long call nothing in the program can draw,** on any thread: OpenCASCADE's calls hold Python's
  lock. What has to move then is drawn by a second program (`busy_box.py`, started with the build's own Python; words and a heartbeat in
  shared memory; it ends when the pipe it holds closes). Say what new work does with `with busy.doing("Exporting %s" % name):`.
- **Windows-only code can be run here:** the published Windows zip's `bin/python.exe` works under Wine 9, PySide6 windows too
  (`env -i HOME=... WINEPREFIX=... DISPLAY=:77 /usr/lib/wine/wine64 .../bin/python.exe script.py`, its input from a pipe, its output
  through `cat`; the session's own environment makes it crash). It shows what user32 answers; it is not a real Windows.
- **Timers run in the middle of `doc.recompute()`** (FreeCAD's progress bar lets the window live), and so does what they call. A design
  that is closed there ends the program: `App::Document::recompute` goes on with a design that is gone. A test server that runs commands
  from a timer, the AI bridge and shortcuts all could get there (2026-12-29: `ai/bridge.computing()`, `hands_off.py`). Qt gives a
  shortcut to its command before an event filter sees the key: filter `QEvent.Shortcut` too, and it is not `spontaneous()`.
- **What builds on a step in error is left out of a recompute, without a word:** it stays "Touched" and shows its old answer. Whoever
  reads a result after a recompute asks for that first (`analysis.left_out`).
  What has a shape is computed again by `timeline_ops._what_uses_them`, what has none by `left_out.py`, both at the end of `settle`:
  earlier the body still has the shape from before the change. `headless/red_step_users_check.py` compares each kind with the same
  design without that step: put a new analysis or view in there.
- **A check without a window starts what the window starts** (`ai.headless.HeadlessHost()` or `timeline_ops.install_guard()`): bare
  FreeCAD misses sketch areas that `sketch_area_fill` makes, and shows red steps that no person can see.
- **Do not use `Shape.tessellate` to draw thin curved faces:** 67,000 triangles for one a few millimetres long, 17,000 for the whole
  solid with `MeshPart.meshFromShape(LinearDeflection=, AngularDeflection=0.5)`.
- **Measure long work in the real window too.** The comparison took the time that was measured headless; the window then stood still for
  minutes more to draw the result.

## Quick, and still the same design (2026-12-29)

- **Whatever computes less has to be compared with computing everything.** The timeline's catching up began to clear FreeCAD's
  "to be computed" marks, and that hid a wrong order: the lid of a box around a circuit board kept the lip of its old wall, all
  steps "up to date". Only `electronics_enclosure` noticed, and by luck. So after a change to `undo_fast`, `timeline_ops`, `preview` or
  `left_out`: change something, note every step's volume, area and mean corner, touch everything, recompute, compare
  (`red_step_users_check.between` and `across` in small). `BoundBox` is a guess that depends on how a shape was drawn: not for this.
- **Compare to 1e-5 of the size, not finer.** FreeCAD itself gives two results for one cut, 1e-6 of the volume apart, depending on whether
  the body's first sketch and step were computed anew with the rest. And change values that stay changed: an Undo after an OK
  that changed nothing takes back the step before it.
- **"Tried that already" needs the whole state.** Suppress knew a round by the picks alone: a chamfer that had its edge back looked like an
  earlier round, and went off without having been tried. By the picks and which steps fail (`timeline_ops._failures_first`).
- **What is computed as a design opens leaves drawings alone** (`doc_opened._waiting`): a dimension computed before its view has lines marks the design
  as changed.
- **An object computed by itself marks nothing that stands on it.** What was made from it has to be asked for (`o in again`).
- **A window with a bar handles events**, so timers run in the middle of its job: they ask `progress_window.working()` first.
- **Undo: measure the first one after opening a design**, not only a later one; what is computed after an undo step is closed is
  noted with it (`undo_fast.late`), or that Undo builds everything.
- **A Redo that brings an object back tells of the object first**, already marked as changed (`undo_fast.brought_back`).
- **`shape.BoundBox` of a drawn shape is too small.** Once a face has triangles, its box is the one of the triangles, and FreeCAD drops the
  gap OCCT adds for that: up to 0.2 mm short on a roughly drawn ball. As a limit ("nothing reaches farther") take
  `face.copy(False).BoundBox` (no triangles: exact for flat faces with lines and circles, cylinders, cones, balls and rings), or
  leave room (`extrude_prism._bound`, `_sure_bound`).
- **A design Luca sends is private, and this repository is public.** Commit messages, comments, tests, the changelog and MEMORY.md say "a big
  design": no name, count, size or picture from it (three messages of 2026-12-29 told how many steps one had). Tests
  use made-up designs. Look through `git log base..tip` and the diff for it before each push.
- **`shape.tessellate(tolerance)` is a trap on a part of the design.** Part's own turns at most 6 degrees from one triangle to the next, however
  coarse the tolerance: for one side of a coil that is forty times the corners it is drawn with. An Extrude through All meshed every part this way to
  know how far they reach: 24 s for each value typed. Ask the boxes first and mesh only the faces that can matter (`extrude_prism._ends_at`), or
  take what is drawn already (`surface_analysis.drawn_mesh`). `Surface.parameter(point)` on a free-form face costs 2 ms each: `getUVNodes()` has them.
- **`isPartner`, not `isSame`,** tells whether a step left a face alone: it gets a new place each time.
- **A step in error is tried again by every recompute** (`failed_steps.py`), and what a file holds as "still to be computed" by every Cancel.
- **What FreeCAD keeps hidden still works:** its Python console wrote down every command, its own tree marked every selected row.
- **Undo forgets a formula's link; setting it again counts as a change** and built everything behind it (`undo_links`, `undo_fast.uncounted`).
- **Measure the second and third action too, not one that happens to be quick:** the first Extrude tried took 1.5 s for a typed value, the next 24 s.
- **Try an idea on the compiled program before asking for a build:** a small library loaded with `LD_PRELOAD` can replace one call of
  OpenCASCADE's. Leaving out `BRepTools::Clean`, which looked like a third of every Undo, gained nothing: meshing goes through the whole shape again
  even when each face has its triangles. Half an hour, not a night of building.
- **Holding the 3D view still during a recompute gains nothing worth it** (tried, taken out).
- **Python's profiler finds the place, it does not measure the gain.** It makes many small calls look two to three times dearer: the timeline,
  browser and bodies after a new sketch were 350 to 400 ms with it and 130 to 160 without. Before and after are measured without it.
- **While a sketch is open, FreeCAD keeps its nodes under "EditingRoot"**, not under the sketch's own RootNode: `sketch_mode.edit_root` finds them.
- **An observer on the window's side (`Gui.addDocumentObserver` with slotChangedObject) must not listen while an object is made:** FreeCAD builds the
  Python side of the half-made view object only to tell it, and that stays a plain one for the session (no preview of a new step). `still_saved.Watch.look`
  goes off with the app's "new object" and on again with the window's.
- **A check's whole output is read, not its last lines:** `grep -aE "BAD|done"` without `tail`. Two failures were missed that way.
- **A release's tests run on our own built program with Python 3.10;** a new headless check is tried there first (`enterContext` is 3.11).
- **A handle that is dragged very quickly gets one move, not many.** What compares "the move now" with "the first move" sees no difference
  then, and the drag is lost. It turned up as a flaky test (`loft_start_points`): compare with where the handle stood (`loft_dots_ui.Dots.stood`).
- **Numbers rounded for a list sit on an edge.** 206.595 became .59 on one machine and .60 on another: a test takes the numbers as numbers and
  allows the last digit.
- **Deleting is the hardest case:** look at the busiest sketch of a design, not at three in the middle. "None computed twice" was true for those
  three, and 99 of 172 were for the next one.
- **A script that several helpers share refuses a missing name.** One without its argument removed the running folders of all of them.
- **The full build tests more than the regular tests:** its Linux part runs on the home server, whose image has no `pytest`. Beta 7's Electronics
  tests need it, and the first full build after them stopped there (`tools/fission180/get_pytest.sh`). After adding a tool that the tests
  need, start a trial build before the day of a release.
- **A picture shown in the headset is paid for by the frame that waits for it.** The palette with a long set of tools open was painted whole for
  each tool the laser came over: 17 ms on a PC, where a frame has 14, and several times that on the Quest. `Panel.paint(fn, only=[places])` paints
  only what changed, big pictures go to the graphics card in tiles (`tile_px`), a new picture comes in a few parts per frame
  (`PaletteUI._paint_changed`), and what is asked of many tools is asked a few per frame (`_ask`). The place of a part is its shape (`QRegion`),
  not the box round it: boxes round the pieces of a ring overlap, and eleven tools were painted for one. The check: the same picture, pixel for
  pixel, as painted in one go (`vr_menus`, C2).
- **Measure the whole frame of the headset, drawing included, in a big design.** The menus were found by timing the app's part of a frame, while
  `vr_scene.drawing()`, round the picture itself, took twice as long as a whole frame has: the small axes of a few hundred joints, sized one by
  one from Python. What many things in the scene need for each picture goes into one node that they share (`vr_scene._Markers`: compiled code
  works out what differs, Python sets the one number that is the same for all). `fake_xr` draws nothing: the size as drawn is checked with VR's
  own OpenGL context and a framebuffer (scenario `vr_joint_origins`). Coin's own offscreen renderer has no context here and crashes.
- **What a picture costs a headset's processor cannot be read from the time it takes here.** The sandbox has no graphics card, so Mesa draws on
  the processor: most of the time measured is the card's work, and samples of a running program blame Coin for it (three estimates of ours were
  wrong that way in one evening, 2026-12-29). Count the OpenGL calls and time the same picture with the calls that draw thrown away: a small
  library before Mesa (`LD_PRELOAD`) that answers `glDrawArrays`, `glCallList`, `glVertex...` itself. What is left is Coin's own work. In a big
  assembly the joints' origins alone were five sixths of it, at 75 calls each; kept as one list each (`origin_marker.py`) they are 13.
- **Coin keeps a drawing as a list on the graphics card only while nothing in it asks for the camera.** `SoShapeScale` does, and so does every
  see-through shape in FreeCAD's 3D view (its triangles are sorted by distance). Put what depends on the camera above the separator that is
  kept, and an `SoTransparencyType` inside it for flat see-through shapes. A separator holds two lists, for all windows together.
- **"The same picture as before" needs a check that the thing is in the picture.** The first runs of `joint_origins` compared pictures without a
  single origin in them and said "the same" six times. Beside every such check there is one that hides, colours or moves the thing and wants
  pixels to change, and one that a single different pixel is seen.
- **A test that passes once is no proof, neither for a fix nor for "the last version did not have this".** `vr_panels` typed 5 instead of 25 about
  one run in two (2026-12-29). One good run of the released version made it look new, three good runs after the fix proved nothing either: the
  log showed that the keyboard's focus had been elsewhere each time. Run it several at a time (pinned to one core each), log the state that
  matters, and count only the runs in which the bad state came up. The cause here: `QMdiArea.activeSubWindow()` is None while another window is
  the active one, so "back to the design" (`setActiveSubWindow(None)`) left Home in front of it. Ask `subWindowList()` for the design.
- **The Windows installer (NSIS) keeps a file's time in steps of two seconds, rounded down.** Python's bytecode names its source's exact time, so a
  third of our files (and about half of the standard library) counted as changed once installed, and were compiled at every start all the same
  (0.1.0-beta.7.0.5's trial run, 2026-12-29). `compile_bundle.py` gives every source an even second before it compiles it. Whatever compares times
  across a packer: try it with an odd second, and check the result where it ends up (`test_installer.ps1`), not where it was made.
- **`dumpPropertyContent` gives a zip file with the time in it** (in steps of two seconds): two dumps of the same property are not the same bytes.
  Compare what is inside (`sketch_solved._content`, 2026-12-29: a check that should spare solves of a big sketch spared none on a slow computer).
- **Code that runs in FreeCAD is also loaded without it.** GitHub's Windows job, and the two unit jobs, run the plain unit tests with no FreeCAD at all.
  A new module that imports FreeCAD or Part at its top, or a function that now asks a real shape something, turned six of their files red an hour and a
  half into the tests of 0.1.0-beta.7.0.6 (`kernel_blend.py`, `origin_marker.py`, 2026-12-30), though every check in FreeCAD was green. Before a push
  that starts the full tests, run `python3 -m pytest` over the unit tests of each changed module and of what imports it, with `FISSION180_FC_CMD` unset
  and `PYTHONPATH=src/Mod/Fission180`. All of them take half an hour on a busy machine; the ones a change can reach are often a few minutes.
- **An endless loop in the geometry engine is worse than a crash**: Python gets no turn, so neither Cancel nor a timer can end it. Two touching round
  walls drafted by the same angle become cones of the same half angle; rounding puts their crossing point a million km away, and OpenCASCADE walks
  there in steps of 0.0001 mm (2026-12-30). Look for the input that sends it there before building a guard with a second program around it.
- **A check that wants "nothing left of the old" must say what would be wrong.** `copies_once_check` wanted no triangles at all on a changed copy; with core
  patches 38 and 49 two walls the change does not touch rightly keep theirs. It now asks that no face has triangles that are not its own.
- **A changed library that is preloaded (`LD_PRELOAD`) in front of the released program makes it end with "double free or corruption" (exit code 134)**
  after everything is done: its global objects exist in both files, and the program's end takes each apart twice (`App::Document::propertyData`,
  2026-12-30). That is the way it is tried, not a fault of the change. Before looking for a crash at closing, run the same without preloading.
- **OpenCASCADE's reader of shapes written as text is not safe for several threads**: read ahead that way, some shapes of a big design came out different,
  with nothing said (2026-12-30). The binary form gave the same shapes every time.
- **What GitHub's tests leave out has to be known when a change relies on them.** Of `shape_study_check` they run the parts "study" and "light" only; "creases"
  needs 4 GB for its solver and has to be run by itself, with nothing large beside it.
- **A setting that FreeCAD reads at its start never counts if Fission 180 gives it back at quit.** `AutoSaveEnabled` was switched off by every session and put
  back at its end, and FreeCAD reads it before `InitGui.py` runs: its own safety copy came every 15 minutes all the same, in every release up to
  0.1.0-beta.7.0.6 (found 2026-12-30 by looking for its file, not at the setting). Look at what the setting does, after a second start and after a kill.
- **Give a call of FreeCAD only what it is made for: a wrong argument can end the whole program.** `Part.Shape(None)` did (core patch 71), and a hunt that
  called everything with wrong arguments found about 150 more (2026-12-30). `try` does not help: the C++ exception runs through Python. Ask
  `isinstance(shape, Part.Shape)` first; a test's stand-in for a shape is such an argument too.
- **"Not back within ten seconds" is not "never".** When a guard refuses what hangs, count apart what was only slow, run those once more with a longer
  limit, and check that nothing which comes back is refused (core patch 68: 840 drafts, none lost).
- **Whoever takes the "not saved" mark away must ask who else has set it.** Three places did not: a save that failed, a view set while a sketch was open, a
  design brought back after a crash. Each lost work without a question. The mark is right or it is there; when in doubt it stays.
- **A test that looks for what Fission 180 does a turn later needs a step of its own with a condition (`step.done`).** `joint_origins` asked for a new joint's
  markers in the step that made the joint, and for a message to be gone that had not come yet: green alone, red on a busy machine.
- **A squashed branch comes back with `git merge -s ours`.** 0.1.0-beta.7.1 went to `develop` as one commit, and the helpers' branches stood on the parts:
  merging the old branch into the new one with `-s ours` (the files are the same) lets everything that follows merge without conflicts.
- **The files `TopoShapePyImp.cpp` and `TopoShapeCompoundPyImp.cpp` have Windows line ends.** Python's `open(...).write` changes all of them: `newline=""`.
- **The unit tests on GitHub run in plain FreeCAD 1.1.4, without our core patches.** A check of something a patch does (a step's shape stays the same
  shape, #29) is red there in every run, and a run cancelled half way does not say so: `voxel_form_check` cost 7.1 a second build (2026-12-30). Such a
  check asks the running program first (`voxel_form_check.same_again()`, `core_patches_check.built()`), and a new headless check is run once in both.
- **`Modified = False` by hand throws work away sooner or later.** Some forty places take FreeCAD's "changed" mark back, because FreeCAD sets it for
  much that is no change. Two lost work (2026-12-30): Finish Sketch compared too little (a named view made meanwhile went without a question), and
  "links found again, nothing to save" ran on a design just brought back after a crash, whose mark is all that keeps its recovery copy. Reading the
  mark first and putting it back right after one's own write is safe; anything longer must compare what was written (`still_saved.py`), and in doubt
  the mark stays. A test for it judges by the file (`saved_steps.held`, `differs`): it differs, then there is a mark.
- **A test that saves must save as a person does.** `Std_Save` in a test is FreeCAD's own; Ctrl+S is `Fission180_Save`, which closes an open sketch, saves
  and opens it again. A lost save "found" with the first did not exist with the second (2026-12-30).
- **A very long QTimer has more time left than it was given.** Qt sets one of 20 s and more to the full second: right after `start(10**8)`
  `remainingTime()` says up to 500 ms more or less, by where in the second it was started. "The share that is over" was a hair below 0 then, and the
  scenario `versions_recovery_unchanged` red in every other run (2026-12-30). Compare such a share with a real margin, never with exactly 0.
- **`isValid()` says yes to a solid with a hole, when a tolerance is as large as the hole.** OpenCASCADE's draft gave such solids (edges with a
  tolerance of 30 mm, or of 1e154): valid, a volume that looks likely, and every boolean with them wrong. Look at `shape.getTolerance(1)` beside
  `isValid()` (`drafting.blown`, `fillet_robust.blown`); it takes no time. Two ways that agree are no proof either when they share the step that
  goes wrong: judge by a part put together from cones and blocks (`draft_cells_check.py`, 2026-12-30).
- **A join of two pieces of one round part can be wrong without a word** (plain FreeCAD 1.1.4 too): both lie on one and the same cylinder
  surface, and where they meet the round face of one ends a full turn from where the other's begins. Half a rod joined to its other half gave
  a third of the rod, half a torus with the other half nothing at all, and that counted as valid. `removeSplitter` makes such pairs (core patch 81 cures that), but `copy(False)` of two halves cut through the
  rod's seam is enough, with patch 81 as well: the surface stays shared, the edges do not. `shape.copy()` of the pieces cures it. Check:
  volume(fuse) + volume(common) is the sum of both.
- **`isValid()` does not see two faces of a solid that run through each other** when they have no corner in common; the volume then counts what
  they share twice (two bosses drafted until they meet: `draft_cells.crossing`). A step that moves faces has to ask whether they met.
- **Holding back a new body's picture needs the whole body, not its steps.** A step that is made shows nothing until it is computed, and the body
  that shows it is gone from the view meanwhile (`held_picture.py`, 2026-12-30). A step in error keeps its last good shape, so two ways to the
  same design may differ there: a check compares what is not in error.
- **"A click comes" is two kinds of event:** the second press of a double click is `MouseButtonDblClick`, not `MouseButtonPress`, for the mouse and for
  VR's trigger alike (`vr_pointer.py` sends the view real mouse events). And a 3D view in a window of its own is not under `centralWidget()`.
- **Dialogs that work in turns: a test that sets the time of a turn to 0 finds the endless loop** (`AT_ONCE = 0.0` in `preview_picture`): "it took
  long, so once more" has to end when nothing is left to do.
- **Still slow after a typed number in a big design, in one block each (2026-12-30, for later):** `timeline_ops.settle_now` after every preview (0.13 to
  0.2 s, though a preview seldom needs it), `extrude_bodies._shares` where the triangles cannot tell (use `common_volume.pieces`), and one step or one
  boolean by itself, which cannot be divided.
- **A new rule in code that puts parts together: compare all made-up parts with the code before it, not only the checks written for the rule.**
  A rule for walls that meet passed its 50 checks, the scenarios and the golden models, and refused about 40 of 1500 drafts that had been right
  (one more never ended): each of its own checks had upright neighbours only. The full comparison found one more gap after
  that was cured. Look for the guilty line by switching the changes off one at a time: two guesses made from reading the code were both
  wrong (2026-12-30).
- **To tilt a free-form wall with holes in it, tilt the whole wall first and cut the holes again.** The way over the wall's own outline (pushed into the
  part, then split by the drafted surface) took OpenCASCADE 4 to 25 s, five tries over, and left a thin collar round each slanting hole: too
  little volume to notice, so it counted as done (`draft_walls._whole`, `misplaced(collars=...)`, 2026-12-30). A limit such as "less than 0.3 % is
  off" lets such faults through: say what kind of rest is allowed (a flat step at a wall's end), not only how much.
- **A result judged by "every face lies where it should" needs a second look by its volume**: a draft in which nothing had moved passed, because the old
  wall lay in one surface with a neighbour. What the tilt adds or takes away is near the sum of area times shift over the wall; far off means look.
- **A step of FreeCAD's own that takes a plane from another part** (PartDesign's Draft by the origin plane of another component, 2026-12-30) reads the plane's
  numbers without asking where the part stands, and says "Link(s) ... go out of the allowed scope" at every recompute: a message in the person's face. Make
  such a step one of our own, with a `PropertyLinkSubGlobal`, from the start (`drafting.of_another_part`); older ones are made that when their plane goes
  somewhere (`drafting.plane_went`, `stood.hand_over`).
- **A step with hidden steps in other bodies has its memory in those, not in itself** (2026-12-30). A Scale or a Mirror uses its own body alone, so where
  the parts stood is written only at its hidden steps: read it with `stood.known(step)` BEFORE one of them is removed, and give it to a new one with
  `stood.enter`. The test that finds this builds the design twice: made with all bodies from the start, and one added after the move.
- **An edit that makes the step anew (another kind, another body) needs `extrude._keep_timeline_place(new, old)`**: without it the step jumps to the end
  of the timeline and its columns in the configuration table are lost. Extrude, Revolve, Loft and Sweep had it, a Box and a pattern did not.
- **OpenCASCADE's merges change the part they are given.** `UnifySameDomain` and `removeSplitter` move curves that the result shares with earlier steps, and with
  shapes kept for later (a thread's cutter). They get a copy: `merge_faces.own_copy`. Not `copy(True)` by itself: it gives every face a surface of its own, and
  `UnifySameDomain` joins the pieces of a free-form wall only when they lie on the very same one. Not `copy(False)`: it shares the curves.
- **`BoundBox` of a part that was drawn on the screen can be a little too small** where it is round (it then comes from the triangles). What is cut or filled up to a part's box takes
  `shape_box.roomy`. Coaxial and parallel cones are what OpenCASCADE's cuts get wrong most: a cone as a free-form face is cut right.
- **"The same volume" does not mean "nothing changed"** (two bevels, one adds what the other takes off): compare the centre of mass too (`ai/executor.Solid.moment`). And when the
  meaning of an AI tool's argument changes, the planner that makes the same calls from a given part must follow (`recognize_core.front_plan`).
- **A Shell whose walls meet under the opening is a sealed hollow:** valid, its walls nowhere too thin, and wrong. `shelling._nothing_opened` looks whether the faces taken away
  are still there. When Shell learns to make more parts, the tests that need a wall nobody can make break: they use an oval foot now.
- **`distToShape` can miss a spot inside a flat face:** ask the edge's orientation which side of it the face is on. A vertex in the middle of a smooth edge is no corner.
- **A pick that had every piece of a face takes every piece** when an edit cuts the face anew (`some_picks.py`), not the one that looks most like the old one.
- **The 3D view's pointer sits on `Gui::View3DInventorViewer`,** and FreeCAD puts its own arrow back after every pan or orbit: a pointer of Fission's own is set again
  (`sketch_cursor.ArrowPointer`). "No tool runs" is `sketch_cursor.at_rest`, not "the arrow is FreeCAD's".
- **A window that has just opened may not have the keyboard yet:** a test that types into it settles first. Enter went to the window behind, and the Save window stayed.
- **How to see that a boolean went wrong when its result counts as valid** (`cut_guard.py`): an edge that belongs to one face only; the middle of a new face that lies inside a
  tool, or outside the base. What helped: one tool after the other, or a round tool in two halves along its length. FreeCAD's automatic tolerance grows with
  the size of the tool (10 x its diagonal x 1e-7): a long tool can take too much with nothing else wrong.
- **A Placement set again, even to what it was, makes FreeCAD draw the object there.** What draws a component elsewhere (an exploded view) must look
  again after every change of the design, not only when a Placement has another value (`animation_view.put_back`).
- **run_tests.sh with a released program tests that program's own copy of Fission 180,** not the checkout's. For the checkout: the plain FreeCAD of `get_freecad.sh`.
- **The Quest app's Python has no `yaml` and no FreeCADGui module at the start of a helper program,** and what it runs needs the x bit under qemu: try it with
  `tools/fission180/android`'s emulated run, not only on the PC.
- **OpenCASCADE's `UnifySameDomain` can go round in circles for good** when pieces of one cone each count the turn from another place (a drafted boss cut
  by a drafted free-form wall, 2026-12-30). `merge_faces.refined` asks it only as a second way, and no more where `removeSplitter` left an edge far off
  its wall: such parts keep their faces in pieces. `merge_faces.cones_apart` says whether a part has such pieces: `draft_cells` does not ask then, and
  every other call goes through `merge_faces.comes_back`, which has the program beside this one try it first (2026-12-31; SURFACE > Merge hung on two
  of the five pieces in `fixtures/least_cones.brep`). Never call `Part.ShapeUpgrade.UnifySameDomain` without it.
  A try that "takes over a minute" can be one that never ends: look with `gdb -p` before making it quicker.
- **When a step's result gets other faces, prove it with a design saved before**: open it (nothing may be computed), change something further up, and compare
  each thing that stands on the step with the same design made anew (`draft_opened_check.py`: chamfer, fillet, sketch, projected edge, hole, joint, colour).
  Without a window the joints follow only after `joints.after_rebuild(doc)`.
- **A cut of two equal solids that were built one after the other can give the whole solid** instead of nothing. Before a comparison counts as
  "different", compare again with `other.copy()`.
- **An undo step that is open belongs to the whole program, and a design that comes to the front joins it with its first change.** Render opens a hidden
  design of its own and brings the person's back in front; what Fission 180 writes "on opening" (names of sizes, `parameters._Opened`) then landed in the
  open step and stayed behind as an extra Undo (0.1.0-beta.7.1's first build, 2026-12-30). Whatever writes into a design because it was activated asks
  `App.getActiveTransaction()` first, and leaves it when a step is open and the design is not being opened.
- **A scenario that needs something GitHub's test run does not have (a renderer) runs for the first time in the full build.** `render_configurations`
  skips there and turned a finished four-hour build red. Before a full build, run by hand what the test run only skipped (its log says "skipped").
- **The same "flaky" scenario in an old build may be cured already.** `joint_origins` failed once in that build; the picture held the late "Saved" message,
  whose cure was in the next branch. Look at the scenario's own history (`git log -- <file>`) between the two commits before hunting.
- **A scenario started by hand without `FISSION180_SCENARIO_FILE` shows what a person sees**: the "Opening ... (1 s)" line of `busy.py` lies in the picture.
- **Run all golden models before a push that touches a module every command goes through** (`merge_faces.py`, `boolean_guard.py`, `bodies.py`):
  `FISSION180_GOLDEN_OUT=<folder>` and `Fission180Tests.golden.runner.main()`, about ten minutes. A guard in `merge_faces.refined()` passed its own 33
  checks and turned 0.1.0-beta.7.1's second build red after 13 minutes (2026-12-30): it refused FreeCAD's merge of two mitred bends for an edge
  0.000002 mm off its wall, and OpenCASCADE's other merge, taken instead without a look, was a broken solid. A second choice is checked like the first.
- **...and the headless checks of the commands that build on it** (`draft_walls_check`, `fillet_*_check`, `direct_edit_check`, `delete_heal_check`):
  the golden models have few drafts of slots. `merge_faces`' limit of 1e-5 mm refused one that was 2.3e-5 mm off, all 734 golden models were
  green, and the third build of 0.1.0-beta.7.1 was thrown away for it (2026-12-30).
- **An edge that removeSplitter makes of several gets the tolerance 1e-7 mm, whatever its pieces had.** Where it lies a little further off its wall,
  OpenCASCADE's check of booleans fails on a part with nothing wrong but that number: `edge.limitTolerance()` puts it right (`merge_faces._on_wall`).
- **A new core patch is followed by every headless check in a program that has it, not only by `core_patches_check`.** `merge_faces_check` took FreeCAD's
  own fault for granted (edges a hair off a merged bend); patch 81 cured it, GitHub's tests run without the patch and stayed green, and only the full
  build's Linux tests, two hours later, were red: the fourth build of 0.1.0-beta.7.1 (2026-12-30). A check of what FreeCAD does wrong allows for the
  day it does it right.
- **A time limit in a test is for a program that hangs.** The unit tests' slowest files now begin first, so five solvers run side by side: on Luca's server
  the weight on a beam took twice as long and ran into 1700 s. Limits are many times the usual time, and a check says its reason in the line that is quoted.
- **The full build's scenarios wait for the AppImage only** (`linux-ready` in `fission180-build.yml`), not for the Windows build and the Linux tests:
  about two hours instead of three.
- **"The runner has received a shutdown signal" on GitHub means: no memory left.** Not a lost machine to be started again, as was done the first time.
  The diary of the unit tests (`unit_parallel.py`, every three minutes) names what ran: a volume was read ever finer where a hollowed form's inside
  wall folds over, and never settled (`volume_exact._Patch.settle`, 0.1.0-beta.7.1.1). A loop "until it stays the same" needs an end that fits what
  never does, and works in pieces of a fixed size.
- **A click that a test loses now and then may be one that a person loses too.** `tabs_left_behind` pressed a tab's x just as the title lost its `*`: the
  bar made all tabs anew, so the button that was let go was not the one that was pressed (red in 7.1's fifth build). A widget under the mouse is renamed,
  not replaced; and the test now changes the title on purpose while the button is down.
- **What a person starts and many steps wait for goes through `in_pieces_ui.operate(doc, words, work)`** (Compute All, Change Parameters, the timeline):
  `timeline_ops.recompute` inside `work` then computes a few steps at a time with the small window up. "Stop" keeps the change and leaves the rest
  waiting (`in_pieces.stopped(doc)`: whoever mends the design by the way asks it first); "Cancel" takes the operation's undo step back, for what
  has to look at the finished design to know whether it can stay. `Cancelled` is a `BaseException`: a `finally` may tidy up, but must not compute.
- **How long the window stands still is the time between two looks at it** (`ProgressWindow.pump`), not the length of a job or of a turn of the event
  loop. Work after the last step counts too: Change Parameters measured every later step's volume for 3 s once all were built (`in_pieces_ui.look()`).
- **Still in one go on a big design**, measured after the last look at the window (seconds of this thread's work), for whoever goes on: the end of
  Unsuppress 0.8, of Delete 0.6, of Suppress 0.5 (half of it `picks.put_back`: one step alone can take a third of a second to say which of its edges is
  which; the rest reads the timeline, most of that `idle_steps._same`); the end of Compute All, twice 0.5 to 0.8 (`compute_ui.problems`, the drawing after
  it); the table of Change Parameters filled again after a value, 0.7 to 0.9; Undo of a deleted step many others stand on, 0.7 (`undo_fast`).
- **A step that uses another part asks `stood.place_of(obj)`, never `obj.getGlobalPlacement()`**, or a part that is moved later takes the step along
  (`unit/test_steps_ask_where.py` names the step). Try a new step in `stood_check.py`: add it to the kinds there, all parts of the check then run on it.
- **The same volume may still be a wrong shape**: a hole that went to another place leaves it as it was. Compare the corners as well
  (`shape_print.alike`), in the body's own coordinates.
- **A script without a window that computes a saved design calls `sketch_area_fill.install()` first** and imports the modules of its steps before it opens
  the file. Without it the sketch areas FreeCAD cannot make by itself are missing, cuts are lost, and the design looks as if a change had broken it.
- **The number of pixels in which two pictures differ says what differs.** `joint_origins` failed now and then with 6305. Measured in the picture, the
  ViewCube was the only thing of that size; with its timer stopped on purpose the scenario failed every time with the same 6305. What lies over the 3D
  view (ViewCube, layout grid, messages) follows it by a timer of its own: a test that compares pictures waits until it has.
- **What moves by itself is told to `harness.busy()`.** The Joint dialog plays a new joint's motion once and puts the part back. Since the browser waits
  for its end (0.1.0-beta.7.0.2) nothing kept the harness from finding all quiet between two frames, and `replay_12` noted a place in the middle of it.
- **A release build's commit needs a run of Fission 180 tests of its own, started at the same time as the build.** 0.1.0-beta.7.1's fifth build was
  green after three hours, and the publishing refused it at once: the commit had been pushed with `[skip ci]`, so the tests had never run on it, and
  they took another hour and more (2026-12-30). When the build is started, look: `gh api "repos/Luca0422git/Fission-180/actions/workflows/fission180-tests.yml/runs?head_sha=<sha>"`.
  None there: start one, `gh api -X POST .../fission180-tests.yml/dispatches -f ref=develop -f 'inputs[repeat]=1'` (with 1 it counts; a repeat run does not).
- **"No race found" needs a race that is found.** Helgrind said 0 errors about reading shapes with several threads, and 0 about reading them as text,
  where one was known to be: the numbers in the test were too short to reach the bad place. Only with a control that turns red (OpenCASCADE's `Strtod`
  from 20 digits on, a quarter of the numbers wrong) does the 0 of the binary form say anything (core patch 69).
- **Ideas for later (speed of the engine), none of them begun:** the archive's text shapes could at least be unpacked by other threads (reading them must
  stay on one, see above); a step "Pipe" refines its result twice and sets its shape twice; a step that adds or cuts computes the common part for its
  preview, the same pair of shapes as the cut itself; some of the 3D view's nodes for points and edges (`SoBrepPointSet`, `SoBrepEdgeSet`) stay in
  memory after their design is closed, with nothing pointing at them (a lost Coin reference).
- **Speed ideas for components in a big design, not begun (2026-12-30).** Still over a second or near it, in this order: Paste New of a big
  component; deleting one (nothing is computed twice: what follows a Combine with a deleted body gets other element names and must be computed, so
  the way is `in_pieces.py`, not less work); the Undo of both (FreeCAD's own Undo: C++); Copy + Paste. Derive and Insert were not taken apart yet.
- **What a dialog leaves after OK is compared with the same change made in one go, on designs made up at random.** Every hand-written check of the picks
  was green, and one made-up design in five came out with an edge, a sketch or a reference on another face, without a word: what is noted for the steps to
  come was forgotten between a preview and OK, between a recompute and what `settle` computes behind a step in error, and when a person moves the history
  marker. Such a script (some kinds of steps, some values, a random order, the picks looked up by their place) takes an hour to write and finds in a
  minute what nobody thinks of. Its own mistakes come first: a "difference" is looked at in both designs before the code is.
- **A check installs what the program installs.** The check of picks on a pattern's copies had an Undo in it and was green, because it did not install
  `undo_fast`: it computed everything after Undo, the program does not. In the program a chamfer went to another copy with the first change after an
  Undo or a cancelled dialog. (`picks.install()`, `doc_epoch.install()`, `undo_fast.install()`.)
- **To see a check red without a cure, run it with the old files from git** (`git show HEAD:...` into a copy of the module), not with the ones in the
  working tree: those had the cure already, and "green without it as well" was wrong.
- **One kept face holds a whole design.** A shape knows the names of its elements, and those the name table of the design it came from. A list that keeps
  "the last few shapes" is emptied when a design closes: it is named in `let_go.KEPT`, and the window scenario `closed_design_leaves_nothing` says which
  list was forgotten (2026-12-30).
- **Look for what is left by the living objects, not by megabytes** (`Fission180Tests/left_alive.py`). Shapes are not in `gc.get_objects()`: they are found
  from what refers to them. Idea: the harness could ask it after every scenario that closes a design.
- **Memory is read some time after the close, in an idle program.** TechDraw lets a sheet go (`deleteLater`) once the event loop is idle again: a reading
  right after the closing script showed hundreds of MB that were gone a moment later. And in a program without trial libraries: one of those keeps in a
  map beside the class what the real change keeps in the class, and never empties it.
- **`malloc_trim(0)` after a close gives the system its memory back, but takes 0.1 to 0.3 s after a very big design**, in the window's thread. Not done.
  Idea: when the program has been idle for a while.
- **A section along a bent line (`DrawComplexSection`) has a size only once it was worked out**, and until then every drawing of its base view fails
  ("Complex section failed to create circular arc to close profile"). Whoever changes the order in which views are drawn asks for these first.
- **Ideas for a very big design, seen in passing and not measured** (2026-12-30): the recovery copy can begin right after a dialog was closed, and holds
  the window then; `form_ui.sync` refreshes the browser and the timeline at once, where the others wait for the next turn of the event loop.
- **Speed ideas for MODIFY in a big design, not begun (2026-12-30).** The dialogs that compute their first preview before they are shown (Align, Move,
  Press Pull, Remove, Replace Face, Silhouette Split, Pattern, Rib, Pipe): `rest_in_turns.py` is the way, `combine_ui._in_turns` a short example. A
  steep draft of a free-form wall takes seconds, and so does a rare fillet or chamfer beside a free-form face. The search for the largest value of Fillet and Chamfer, and Shell's first try. `live_shapes.py` makes triangles of its own in three
  places. PLASTIC, Direct Edit of meshes, the flat pattern and Design Advice were not measured one by one. In `extrude.py` the `isValid` after
  `refined()` could be left out where `merge_faces.untouched(shape)` says that nothing was merged.
- **Do not use `makeOffsetShape(..., fill=True)` for several faces.** Its walls are a loft (`BRepOffsetAPI_ThruSections`), and that matches the edges
  of the two rims by their direction from the middle as soon as it counts them unlike, which it does when some faces are reversed and some not:
  three sides of a plain box, 2 mm inwards, never came back (2026-12-30). `thick_rim.py` matches them by the offset's own element names. One face is safe. Shell
  still uses that loft with rounded corners for the skin of a part with free-form faces (`shelling._skin_made`): of 3,000 such skins, 1,799 of them with
  those rims, none took longer than 0.4 s (2026-12-31), so it stays.
- **`isValid()` says nothing about corners.** OpenCASCADE's sharp offset puts one corner half way between two ends that do not meet and widens its
  tolerance over the gap (half a millimetre and more on a hexagon's side and bottom). The edges are right, only the corner is not: look at
  `Vertex.Tolerance`, and at `shape.check(True)` for faces that run through each other. Since 2026-12-31 Thicken and Offset look at both themselves
  (`surface_geom._sound`, `_corners_right`; `runs_through.place` for the faces: `check(True)` takes several times as long on larger or free-form
  parts, and calls faces that only touch wrong too): refused in words, a yellow note on a
  step from before. A large tolerance alone proves nothing: booleans leave corners with one as wide as the thickness whose edges do meet there, and
  `limitTolerance` on a copy that stays valid tells the two apart (`surface_geom._tightened`).
- **A boolean can lose whole walls and call the rest valid.** Of 456 made-up parts thickened with rounded corners 13 had lost up to nearly all of
  their volume, and 16 more were refused, many of them simple ones (2026-12-31). What `A.common(B)` should be is known without a boolean: ask some
  hundred places whether they are in A, in B and in the result, by their meshes (`runs_through.common_of`, about 0.2 s). One place per face, or the
  volume, did not notice a sixth of a wall that was gone. Then another way to say the same mostly works (`surface_geom._ROUNDED`: with a little
  fuzziness, piece by piece, by cutting).
- **Slow: a rounded Thicken with free-form or round sides** (one in seven over a second, a few 10 to 27 s; the booleans of `_round_corners`). Its dialog
  has it made in the program beside this one and gets the solid back (`tries_outside.made`), so the window lives; a recompute without the dialog
  still makes it here. Quicker, not begun: take away only what is left over at each corner that opens, in place of the whole solid with all bars and balls.
- **A dialog that asks the program beside this one first** builds inside `tries_outside.no_wait()`: `vetted()` then gives the question back, the dialog
  waits with `value_limits.Heard` and builds again (`surface_ui._HeldNumber._built`). While it waits nothing may look at the step's error text:
  the status line would begin its own search for the largest value.
- **Some fillets and chamfers never come back from OpenCASCADE** (2026-12-30; 14 of 23,125 tried sizes on 900 made-up parts, and as many more took over
  4 s). There is no one place in the kernel, so there is nothing to patch. Nearly all lie within half a percent above the radius of the arc or ball they
  run along, and only just above it: 4.0001 mm on a rod of 4 never ends, 4 and 4.001 come back. The rest are bevels far past the faces. The same rod
  drawn the other way round refuses at once, so one part proves nothing. `blend_beside.harmless` says which are surely none of these (2 ms for an
  edge); the others are made in the program beside this one first. Whatever makes a round or a bevel goes through `blend_beside.made` or
  `round_edges`, since 2026-12-31 ribs, lips and the AI's search for the largest size too (a search closes in on just these sizes). Left as they are
  (`grep makeFillet`): bosses, snaps and sheet metal corners, of which none hung in 8,700, 4,500 and 6,000 tries; code parts, which run in a program
  of their own with Cancel and a time limit; a board's corners and a screw's head, whose sizes are ours and small; and, by reasoning only, pattern
  copies and the walls under a Shell, where the size and the arc change alike and the first was made. To look for such a size, take those from 1 to
  1,000 millionths above each arc's radius: steps of 0.001 mm miss it.
- **`tries_outside.Later` is a `BaseException`.** As an `Exception` it was taken for "this size does not fit" by whoever tries several ways, and kept
  as such. FreeCAD still catches it when a step is computed: that step is in error and says nothing of the size, so ask
  `tries_outside.end_if_later()` before you judge a step.
- **The program beside this one has a solid, not the steps it comes from.** Whatever looks at the steps (a modeled thread or tapped hole, whose
  grooves are taken off and cut again) finds none there and says "too big" about sizes that fit; the search for a smaller one then goes on for minutes.
  Send along what is read from the steps (`fillet_robust.thread_facts`), and where something is missing raise `tries_outside.CannotSay`: nobody could
  say, so it is made here (2026-12-31).
- **A text that names the same shape in two programs** must round what is nothing but noise: a middle at 1e-17 differs from one at -3e-17.
- **`slotBeforeRecomputeDocument` comes only with a window**, and `obj.recompute()` tells nobody beforehand.
- **A program forked from one that has made a cut hangs in its first cut** (OpenCASCADE's threads are not there): in a hunt over made-up parts, make the
  part in the child, or it finds "endless" calls that are none.
- **`Shape.sewShape(tolerance)` ignores its tolerance** and always sews with 1e-6: `TopoShapePyImp.cpp` reads the number and calls `sewShape()` without
  it (FreeCAD's own fault, not repaired yet, 2026-12-30). `loft_skin.py`, `shell_past.py`, `thread.py` and `mesh_fit.py` pass a number that does nothing
  today. The repair is one word, but lofts, shells, threads and mesh fits may come out differently with it: run their checks and the golden models then.
- **What still holds the window when a drawing of a very big design is looked at after an edit** (2026-12-30, with core patches 44, 63 and 65): one piece of
  1.3 to 2.6 s of processor time for each view, before TechDraw's own thread begins. `DrawViewPart::execute` copies all parts of the view
  (`BRepBuilderAPI_Copy` in `makeGeometryForShape`), then copies them again to scale and turn them (`centerScaleRotate`), and does so for each view of
  the same parts. Painting the new lines is in pieces of up to 1 s. All of it is C++. Idea: the copies in the thread that finds the lines, or one copy
  for all views of a sheet. Our own part is some tenths of a second.
- **A view does not lose lines when the design is used while it is worked out** (2026-12-30): turned, meshed again, its bodies computed, saved, another
  outline search in the window, each during the job of each of four views: 40 of 40 as when nothing happens, with core patch 84 and four threads, and
  without it with one. TechDraw's copies are enough. To test such a thing, write down that the action ran *during* the job and that the lines are new
  objects: two earlier tries were "all right" because neither was the case.
- **What a trial program lacks shows in its stack.** Two thirds of a wait were `BRepBndLib::AddOptimal` out of `findCentroid`: that is FreeCAD without core
  patch 44, which is in the program since 0.1.0-beta.7.1. Look which patches a trial program has before a figure from it is believed.
- **What is noted for the steps to come must live until each of them is computed** (`picks.Keeper`, 2026-12-31). A step without element names (a coil, a
  written step) numbers its edges anew, and a fillet after it finds its own edge only by what was noted while the steps before were computed. That was
  forgotten too early in one case after the other, and each time the fillet went to another edge without a word: at our own Stop, behind a step in
  error, when both came together, and at Esc in FreeCAD's progress bar ("Abort the operation?"), where nothing is in error and nobody asked for a Stop.
  Any new way to end a recompute early belongs in `_broken_off`, `_behind_red` or `_Stopped`, with a case in `picks_renumbered_check.py`.
- **An abort of an undo step puts back the shapes, not the red flag**, and marks every step it held as changed, also when each value is as before. So take
  back first and compute then, or the next change computes all of it once more (`parameters_ui.accept`).
- **Random jobs against "all in one go" find what no thought-out test does.** Design A does a row of jobs with stops, undo and refusals; design B gets the
  same end values in one go; then compare volumes, picks and what is remembered. Nearly every silent wrong pick of 2026-12 was found so. What
  is apart is first of all a question to the script: it must build, settle and take back exactly as the program does, both designs must hold the same
  values (print them; a value that was refused in one of them looked like a fault of ours), and FreeCAD's own noise is what two runs of B differ by.
- **A check that never reaches its case is green.** Before it is believed, put the old fault back: only then may it turn red, and for the reason meant. The
  fault put back must be the real one, not something near it. Twice a first version of a check did not reach the case at all.
- **What Qt has queued with `singleShot(0)` is no timer event.** FreeCAD's progress bar lets it through between two steps of a recompute, and an event
  filter for timers does not hold it. What reads and keeps something of the design asks `doc.Recomputing` first, or goes through `turns.soon`. What
  computes there is refused ("Recursive calling of recompute") and is lost if nobody asks again: return, the end of the recompute looks once more.
- **Known: the rim of a hole stays red when nothing tells its two ends apart.** The step that named the face beside the rim was deleted while the hole
  touched the side of its part (the rim was two arcs). Back inside, both ends of the hole have the same origins (the cylinder, and a face without
  one), so the pick is not guessed: pick it again. A red step, no silent change. To see it:
  `OWN_PATTERN=1 WAYS=stop_first JOBS="suppress unsuppress move delete" ON_AGAIN=1 MORE=2 tools/fission180/random_designs/run.sh timeline_jobs --seed 42 --only 43`.
- **With a sketch open, the keys wait for the end of a short recompute** (`recompute_keys.py`): a test of Esc in a recompute has to close the sketch.
- **`pgrep -f NAME` inside `bash -c "... NAME ..."` finds itself.** Wait for a line in the output file.
- **A pick FreeCAD lost ("?Face9") still has its old number, and that number is a guess** (2026-12-31). Our own shell and draft computed with it: another face
  in 30 of 267 random edits, green and without a word. Refusing it always was wrong too: a sketch drawn anew with as many curves gives the same numbers, so
  designs that had come out right turned red. The number counts only with a second sign (`refind.still_it`). Before a step refuses what it took until now,
  open designs saved by the released version and compare: `git archive` of its module, run in plain FreeCAD, saves them in a minute.
- **A test design that is "drawn anew" needs new curve numbers:** add the new curves first, then delete the old ones. `sketch.Geometry = [...]` and
  `deleteAllGeometry()` begin at 1 again, and a face in the same place FreeCAD finds by itself: move it a little as well.
- **A click test aims at the whole way of the laser, not at the spot alone** (2026-12-31). The Quest journey's click on the
  XZ square was red once with Monado: the squares' size goes by where the headset is, Monado's moves, and at some sizes the
  solid's top face lay behind the fixed spot, which takes the click (as it should). Found by forcing the size
  (`PlanePicker._vr_side`) and clicking at each; the step now picks the spot whose way passes farthest from the solid.
- **A step that takes another one's place turns the sketches behind it** (2027-01-01). Fission's own Fillet or Shell has the same faces as FreeCAD's, but a face's plane may
  come with other axes, and the sketch on it turns by a half or a quarter, also one on the face of a step further on. Nothing was red: the hole was on the
  other side of the part. Whoever swaps a step calls `sketch_lies.note`, as `fillet_sets.replace` and `shelling._repoint` do.
- **The random parts' own faults look like Fission's.** Half of what a night first called wrong was the tester: a made-up hole beside its face, a judge that asked OpenCASCADE's distance
  (wrong at times) without a second opinion, a click script that looked for "Rectangular Pattern 2" after the first one was deleted (the timeline counts anew) and
  went on without a word. Play the recorded recipe with the tools and by hand first; where the two differ, read what the script did.
  Before you look for the bug in Fission, work the step out by hand: a round of 1.5 on four corners 14.5 high takes 4 x 1.5² x (1 - π/4) x 14.5 = 28.0055 mm³, and
  Fission had taken exactly that (2027-01-02: the sums had left a copy's corners sharp; and their grid of 0.3 mm did not see a gap of 0.14 in a shell). Each goes into `known.py`.
- **A limit outlives its reason.** "At most 60 faces" was right for cutting a part along all its moved faces at once; group by group, 103 faces take 10 seconds.
- **What decides how a part comes out counts its work, never the seconds** (2027-01-01). The repair of a cut had 15 seconds. It took 13 on a busy computer here, and on GitHub's the
  time was up and the wrong part stayed. A clock is only the last resort, far away. To find such a place: give the program a clock that moves on by itself at every look
  (`FIXED_CLOCK` in `night/fixed.py`), not a quicker one, which fails or passes by how busy the machine is.
- **One slow question hides in a quick routine.** "Is this point inside?" takes 0.3 ms as a rule and 25 ms on a part of thirty faces with cones and crossing tubes
  (`inside_solid.py` asks the nearest face there). Measure a repair that seems slow question by question before it is given more time.
- **`xr_check.sh`'s checks 6 to 8 skip themselves in a fresh sandbox, and "passed" at the end does not count them.** They need: gl4es for Linux (`quest_spike/build_linux.sh`, or
  a link to one built earlier at `.fission180-cache/quest-spike/build/linux/gl4es`), Qt's Linux kit (only `qtbase` and `icu` of the host archives that `android/deps/qt-pyside/build.sh`
  pins, unpacked as `.fission180-cache/android/qt/6.8.3/gcc_64`) and Qt's source (`qtbase-everywhere-src-6.8.3.tar.xz`, pinned in `deps/qt-android-plugin/build.sh`, in
  `.fission180-cache/android/src/qt-android-plugin`). A minute of downloads; no Android build is needed. Check 8 (every character shown is in Android's fonts) matters whenever
  more of the program goes to the headset.
- **A tool that got better fails the tests that wrote down what it could not do.** Shell makes walls it refused before, and `shell_rounded_box` and `limits_review` still waited for
  the refusals (2027-01-01). Before such a push play every scenario that opens the tool (`grep -l` for its ribbon name), not only those named after it; then prove that the
  new result is right by separate maths before the number in the test is changed.
- **The headset's and the phone's checks are not in `run_tests.sh`.** (2027-01-02) Everything of `run_tests.sh` was green here for beta 9, and the tests on GitHub were
  red after eight minutes: `flat_mode_check.sh` wanted a glyph for the letters of the new languages, which are Android's own (`android_fonts_core.device_draws`).
  Before a release's first push run `tools/fission180/android/quest_mode_check.sh` and `flat_mode_check.sh` too: a few minutes.
- **A name made of a hash can end in digits, and FreeCAD counts those.** (2027-01-02) `tFd3943497681862`, the name of a face taken over from another design, came back from
  FreeCAD with another number: it keeps the digits at the end apart as an `int` (so "07" is 7, and ten digits or more overflow). The design's random id decides, so one
  run in a hundred was red and nobody could repeat it. Let such a name end with a letter (`taken_over._call`). Any name given to `ElementMap` is subject to this.
- **A test that fails once in a hundred runs: make the chance itself.** 400 repeats found nothing. What found it: work out from the length of the message which of the runs it
  was ("[571 chars]" told "edited" and "redone" lines, so the linked run), list what is random there (the design's id, FreeCAD's first object number, the ;D numbers of
  twins), and force each. Set `maxDiff = None` in a test that collects lines, or the log on GitHub shows only the first one.
