# What works on the desktop but not (or badly) in VR: an audit (2026-12-14)

Branch `experimental-vr` at 5be5a79d82 (0.1.0-beta.4.3.2.vr.3.1). I only read the code and the
docs. Nothing was run and nobody looked through a headset. "Needs a headset check" marks the
places where the code cannot settle it. Paths are under `src/Mod/Fission180/` unless they start
with `docs/`.

How VR works today, in one paragraph: the laser sends mouse moves, presses and releases to
the 3D view (`fission180/vr_pointer.py`). Top-level windows (dialogs, message boxes, menus,
drop-down lists) and FreeCAD's task panel are shown as panels on the left controller and can be
clicked through (`fission180/vr_windows.py`, `fission180/vr_panels.py`). X shows the browser and
the design timeline. Y shows the ribbon's active tab. ≡ gives documents, File, workspaces, tabs
and VR's own settings. A number pad opens for spin boxes and for the two kinds of value box that
float over the 3D view (`fission180/vr_keypad.py`). Nothing else from the desktop reaches the
headset: Qt widgets drawn **over** the 3D view or inside the main window (docks, labels,
overlays), tooltip windows, double-clicks on the design, keyboard keys and modifier keys.

## Already known and being fixed now (not in the findings)

No Home screen in VR · no AI panel in VR · clicking a face in the View tab freezes VR for 3 s ·
the desktop View button does nothing · closing a big design freezes VR · the controllers' A/B/X/Y
letters disappear when lit.

## Top 10

1. **You can't type a sketch dimension. BLOCKING.** You try: Sketch Dimension (D), click a line,
   place the dimension, type 25. What happens: Fission's in-place dimension box
   (`DimensionEditor`, a plain text box named `Fission180DimensionValue`) sits over the 3D view,
   so VR doesn't draw it. The number pad never opens either, because the pad only serves spin
   boxes, number-only fields and the two boxes `Fission180ArrowValue` / `Fission180SketchValue`.
   The dimension keeps the size you happened to draw. A sketch fillet's radius dimension goes
   through the same box.
   Proposal: let the pad serve this box too (its keys already cover numbers and + − × ÷ ( )),
   showing the value on the pad's top line as it does for the other boxes.
   Evidence: `fission180/sketch_mode.py` (`DimensionEditor`, `edit_dimension`),
   `fission180/sketch_dimension_tool.py`, `fission180/vr_keypad.py` (`value_field`,
   `VIEW_BOX_NAMES`, `view_box`).

2. **Double-clicking on the design does nothing. BLOCKING** (you can't change a dimension
   after the fact). You try: double-click a sketch dimension to change it, double-click a
   curve to select its whole chain, double-click the end of a line to stop the chain, or
   double-click a sketch text to edit it. What happens: VR only ever sends press, release,
   move and wheel to the 3D view, never a double-click. Panels do get double-clicks, so the
   browser and the timeline are fine.
   Proposal: when two trigger clicks land in the same spot within Qt's double-click time, send
   the second one as a double-click. `vr_panels` already counts clicks this way.
   Evidence: `fission180/vr_pointer.py` (`Pointer.button` and `_mouse_event`: only press,
   release, move and wheel), `fission180/sketch_mode.py` (`double_clicked`, `chain_clicked`,
   the double-click branch near line 2482), `fission180/text_ui.py` ("double-click it to change
   it").

3. **When something goes wrong, VR shows no reason. BLOCKING** (this is the "I have to test
   everything to find what's wrong" problem). You try: a tool that can't start ("Select a face
   first"), a timeline step that can't move there, the sketch tool's prompt ("click the
   centre", or a refusal shown in orange), or why a tool is greyed out. What happens: Fission
   says these in a tooltip next to the mouse. That's `commands.tell`, with **524 calls in 122
   files**, plus other `QToolTip.showText` calls. VR skips tooltip windows on purpose. The
   sketch prompt is a label over the 3D view (`sketch_draw.Hint`), which VR doesn't draw. In
   the headset, the tool just seems to do nothing.
   Proposal: a short message line in VR next to the laser's dot (or on the right controller's
   status display) that shows any tooltip text and the sketch prompt, refusals in orange, and
   fades after a few seconds. Holding the laser still on a panel item could show its tooltip
   the same way.
   Evidence: `fission180/vr_windows.py` (`shown_windows`: `skip_types` includes ToolTip),
   `fission180/commands.py` (`tell`), `fission180/sketch_draw.py` (`class Hint`),
   `fission180/timeline_ui.py` (`QToolTip.showText` with the reason).

4. **There is no Esc. ANNOYING** (you hit this all the time). You try: stop a constraint tool
   that keeps waiting for more picks, cancel a half-placed rectangle, close a value box, leave
   Select Other. What happens: the only way is A, then pick Cancel on the right-click menu,
   which opens on the left controller, not where you are pointing. The left trigger only backs
   out of VR's own menus. B does nothing.
   Proposal: **B = Esc** (A is already the right click). That frees your hand from two steps
   for every cancel.
   Evidence: `fission180/vr_input.py` ("B is free"), `fission180/sketch_marking.py` and
   `fission180/marking_menu.py` (OK and Cancel on the ring), `fission180/sketch_constrain_tools.py`
   ("Esc ends it").

5. **You can't type words. ANNOYING, and BLOCKING for text.** You try: rename a body,
   component or sketch, write text with SKETCH > Text (your turntable has engraved letters),
   emboss lettering, name a user parameter, type `width/2` into a box, search with S, search the
   Appearance library. What happens: there is no keyboard in VR. The "Type the name on the
   keyboard" note only appears for Qt's file Save dialog and Qt's text question, not for
   Fission's own boxes, so there is no hint either. A slow second click on a browser row even
   opens a rename box you can't type into.
   Proposal: an **ABC page on the number pad** (a QWERTY layout in the same place on the left
   controller) for any text field, with the pad's ABC key switching to it. That also lets you
   type parameter names into number boxes.
   Evidence: `fission180/vr_keypad.py` (`value_field`: "names are typed on the keyboard"),
   `fission180/vr_panels_core.py` (`TYPED_NAME_KINDS`), `fission180/inline_edit.py`,
   `fission180/text_ui.py`, `fission180/browser_ui.py` (`_slow_rename`).

6. **Change Parameters can't be edited. ANNOYING, close to blocking for parametric work.** You
   try: Modify > Change Parameters, double-click a value, type 40. What happens: the table's
   value and expression cells use plain text editors, which the pad ignores. The same goes for
   "+ User Parameter". The dialog itself shows up and scrolls.
   Proposal: the pad (and the ABC page from item 5) for the Expression and Value cells.
   Evidence: `fission180/parameters_ui.py` (`RowDelegate.createEditor`: a QLineEdit with no
   validator; `AddParameterDialog`), `fission180/vr_keypad.py` (`value_field`).

7. **No Shift or Ctrl, so no multi-select outside a tool. ANNOYING.** You try: select three
   edges, then Fillet; select two sketch lines, then Equal; select several bodies to hide or
   delete; hold Ctrl to place a sketch point without snapping. What happens: a plain click
   replaces the selection, and VR has no modifier keys (it reads the real keyboard's). Picking
   inside a tool works, because clicks add there. Box selection also works.
   Proposal: hold the **left trigger** (when no left-hand panel is open) as Shift while the
   right trigger clicks, or have a "+ add" switch on the status display.
   Evidence: `fission180/selection_core.py` and `fission180/sketch_select_core.py`
   (`click_plan`), `fission180/vr_pointer.py` (`keyboardModifiers()`),
   `fission180/sketch_draw.py` (`snap_for`: Ctrl frees the point).

8. **The navigation bar's settings are missing in VR. ANNOYING.** You try: Snap to Grid,
   Incremental Move or Set Increments (this matters for precise arrow drags with a shaky
   laser), Grid Settings, show or hide all sketches, construction planes or origins at once,
   "Shaded with hidden edges", the environment, the ground shadow. What happens: the bar is a
   widget over the 3D view, so VR doesn't show it. ≡ > VR only has FreeCAD's draw styles and
   Hologram. The browser's eye icons still work one item at a time.
   Proposal: a **View page in the ≡ menu** built from the same list the desktop bar uses
   (`ribbon_config.NAV_BAR`), the way ≡'s File page is built from `FILE_MENU`, so it can never
   drift from the desktop.
   Evidence: `fission180/navbar_ui.py` (`NavBar(area)`), `fission180/ribbon_config.py` (`NAV_BAR`),
   `fission180/vr_menus.py` (`_draw_style`, the File page).

9. **Any long calculation freezes the headset picture, with no "working" sign. ANNOYING, and a
   comfort problem. Needs a headset check.** You try: Extrude on a detailed body (9 s of
   FreeCAD's own fuse on your platter), Compute All, a big fillet, Insert STEP. What happens:
   VR draws its frames on the same thread that computes, so no new frame is drawn until the
   work is done. The controllers and the world stand still while your head moves. The two
   freezes being fixed now are two cases of this.
   Proposal: let the VR module keep sending the last picture with a small "Working…" note from
   a thread of its own while Fission is busy (C++, so a full build). Meanwhile, move more heavy
   work out of the process, as patterns and toolpaths already are.
   Evidence: `fission180/vr_view.py` (`_tick`, `_watch_for_freeze`), `docs/fission180/vr-view.md`
   ("the VR pictures are drawn on the same thread").

10. **You can't see the selection box. ANNOYING. Needs a headset check.** You try: hold the
    trigger on empty space and sweep to select many sketch lines. What happens: the box is a Qt
    widget over the desktop 3D view (`RubberBand`), so VR doesn't draw it, and you select
    blind. Whether the box is a window or crossing box depends on left or right as the pointer
    camera sees it, which may not match your hand's left and right.
    Proposal: draw the box in VR (a frame from where the laser started to where it is now) and
    pick window or crossing from the hand's own sweep.
    Evidence: `fission180/selection_ui.py` (`band_of`, `RubberBand(gl)`), `fission180/vr_pointer.py`
    (`next_pixel`, `carry_up`). The test `Fission180Tests/gui/scenarios/vr_pointer.py` only
    checks that the box finds the part.

## The rest, grouped

### Annoying (modelling)

- **The selection read-out isn't in VR.** Select a face and the desktop shows its area at the
  bottom right of the 3D view, or the distance and angle between two picks. In VR you see
  nothing. Proposal: show it under the scale on the right controller's status display.
  Evidence: `fission180/properties_readout_ui.py` (a label on the main window).
- **A new sketch doesn't turn to face you.** On the desktop, Create Sketch and Look At turn the
  camera to face the sketch. VR leaves the world alone on purpose, so a jump can't make you
  sick. Sketching on a plane you see at a slant means turning the world by hand. Proposal: an
  opt-in "Face the sketch" in ≡ that turns the world smoothly. Also needs a headset check:
  **Slice** picks which half to cut away from the desktop camera's direction, not yours, so it
  may hide the wrong half in VR. Evidence: `fission180/sketch_mode.py` (`set_slice`, `look_at`),
  `docs/superpowers/specs/2026-12-11-vr-port-design.md` 8b.
- **No expression editor or parameter names in number boxes.** The pad only has digits and
  operators, and the "fx" expression dialog needs typing. Item 5's ABC page fixes this.
  Evidence: `fission180/vr_keypad_core.py` (`ROWS`).
- **Dragging from a dialog onto the model doesn't work.** Appearance's "drag a look onto a
  body" and the Data Panel's "drag a design into the view" use Windows' own drag and drop, which
  VR can't do. Appearance still works by clicking a look, then a body. Evidence:
  `fission180/appearance_ui.py`, `fission180/data_panel_ui.py` (QDrag).
- **The right-click menu opens on the left controller, not where you point.** It works, but
  Fusion's quick flick gestures aren't possible. This follows your "all dialogs on the left
  controller" rule, so it's only worth changing if you want to.
  Evidence: `fission180/vr_windows.py` (`Popups._show`).

### Other workspaces (fine unless you want them in VR)

- **Drawing: not usable.** The sheet is a separate tab, not a 3D view, so VR keeps showing the
  3D design. The DRAWING tools then wait for clicks on a sheet you can't see. Proposal: show
  the sheet as a large panel in front of you (a drafting board) and click through it like the X
  panel. At least, say "Drawings are on the desktop" in VR. Evidence: `fission180/vr_view.py`
  (`active_view` falls back to the document's 3D view), `fission180/drawing_ui.py` (`PageInput`).
- **Animation: no timeline.** The Animation timeline (playhead, bars, storyboard tabs, Space to
  play) is a dock that VR doesn't mirror, and X shows only the browser there. Proposal: in
  Animation, X shows the animation timeline in place of the design timeline. Seeing an exploded
  view at true size would be great in VR. Evidence: `fission180/animation_timeline_ui.py`
  (QDockWidget), `fission180/vr_windows.py` (`XPanel` mirrors only `browser_ui` and
  `timeline_ui`).
- **Simulation results: colours without a scale.** The stress colours show in VR, but the
  legend, the min/max and probe tags and the animation bar are widgets over the 3D view.
  Proposal: mirror the legend as a panel. Evidence: `fission180/simulation_results_view.py`
  (`Legend`, `TagLayer`, `AnimationBar`, `overlay_parent`).
- **Manufacture: probably works. Needs a headset check.** Its dialogs are task panels or
  windows, the Simulate player is a window, the setup tree is in the browser, and toolpaths are
  drawn in the scene. Evidence: `fission180/manufacture_view.py`,
  `fission180/manufacture_simulate_ui.py` (`Player`, a Qt.Tool dialog).
- **Data Panel: not in VR.** It's a dock. ≡ > Open still works. Evidence:
  `fission180/versions_ui.py` (DATA PANEL dock).

### Nice to have

- **Take a photo from the headset.** File > Capture Image takes the desktop's view. The VR
  module can already save a picture (`snapshot`), so ≡ could offer it. Evidence:
  `fission180/vr_view.py` (`snapshot`), `fission180/capture_ui.py`.
- **A messages page in VR.** The report view (the log) isn't in VR. A ≡ page with the last
  `[Fission 180]` lines would help diagnose problems without taking the headset off. It pairs
  with item 3.
- **FreeCAD Tools.** FreeCAD's own workbench toolbars aren't in the Y palette, which is built
  from Fission's ribbon tabs only. Evidence: `fission180/vr_menus.py` (tabs from
  `ribbon_config.TABS`).
- **Command search (S).** It needs typing. The Y palette covers the same commands.
- **Recent tools.** "Repeat" is on the right-click menu. A "recent" arc on the Y palette would
  save trips.

### Known and deferred (from MEMORY / CHANGELOG), how they rank now

- Value boxes beside the shape (a sketch tool's, Extrude's) aren't drawn; the value shows on
  the pad's top line. **Annoying.** This is the same family as item 1, so one fix could cover
  both.
- Constraint icons are half size. Other on-model texts drawn the same way (SoText2: origin
  plane names, the protractor's angle, handle labels) are probably small too. **Needs a headset
  check.** Evidence: `fission180/origin_look.py`, `fission180/protractor.py`,
  `fission180/handles3d.py`.
- SoAutoZoomTranslation is about 1000x too small in VR (the axis origin and datum coordinate
  systems). **Needs a headset check.**
- One pick size is shared between the desktop and VR (C++). **Annoying.**
- The pad covers the X panel's corner, sliders stutter near the key colour, the thumb rest has
  no glow. **Minor.**
- Undo while drawing lines only restarts the chain when the desktop shows its end. **Annoying.**

## What the code says already works (no need to test each one)

- Every ribbon tool can be started from Y, including the contextual SKETCH tab and pinning.
- Task dialogs, message boxes, drop-down lists, right-click menus and Select Other show as
  panels and take clicks, double-clicks, right-clicks and the stick as a scroll wheel
  (`fission180/vr_panels.py`).
- The number pad works for every spin box: feature dialogs, Extrude's arrow box, a sketch
  tool's length and angle boxes, FreeCAD's sketch boxes (`fission180/vr_keypad.py`).
- X gives you the browser's eye icons, expanding rows, activating components, Copy / Paste /
  Delete / Rename menus (typing aside), the timeline marker, double-clicking a step to edit it,
  and reordering.
- Measure, Section Analysis, Interference, Center of Mass and the surface analyses are task
  dialogs plus drawings in the scene, so they should work (a headset check is still worth it
  for the handle sizes).
- OK and Cancel are on the right-click menu's ring; Undo, Redo, Save (with the default name),
  Open, New, Insert and Export are in ≡ (Qt's own file dialogs while VR runs).

## Could not tell from the code (needs a headset check)

Joints (are the snap points the right size, and can you pick them?) · Hole placement snaps ·
the sketch grid's spacing and snapping in VR (FreeCAD sizes the grid from the camera) · whether
tall dialogs such as Preferences are readable at their reduced size · what Virtual Desktop
shows during a freeze (item 9) · window vs crossing in box selection (item 10) · which half
Slice hides.
