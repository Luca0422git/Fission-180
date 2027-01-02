<!-- A copy of docs/fission180/parity/ui-shell.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: interface shell (outline 7.1, 7.3, 7.14)

Source: five screenshots of the owner's stock Fusion (dark theme), 2026-10-09: the SOLID tab with
the CREATE, MODIFY, CONSTRUCT and INSERT menus open, and a sketch with the SKETCH tab and its
CREATE menu. Implemented in `src/Mod/Fission180/fission180/` (`ribbon_config.py` = layout data,
`theme.py` = colours, `shell.py` = on/off logic). Status: **first pass, not yet signed off**.

## Measured colours

| Element | Colour |
|---|---|
| Ribbon, tab row, browser header, timeline, nav bar | `#3b4453` |
| 3D view background (flat) | `#2a2a2a` |
| Drop-down menu background | `#454f61` |
| Text | `#f5f5f5` |
| Icon blue (feature faces) | about `#73c5ff` |

## Layout (top to bottom)

1. Application bar: quick access (home, data panel, file, save, undo, redo), document tab in the
   middle, account/help on the right. **Fission 180:** menu (all FreeCAD menus), new, open, save,
   undo, redo, document name centred, command search on the right.
2. Workspace button `DESIGN ▾` on the left, spanning the tab row and the icon row.
3. Tab row: SOLID, SURFACE, MESH, SHEET METAL, PLASTIC, MANAGE, UTILITIES; a contextual SKETCH tab
   is added and selected while a sketch is open.
4. Icon row: groups of large icons, each group with `NAME ▾` underneath that opens the full menu.
   SOLID: CREATE, MODIFY, CONFIGURE, CONSTRUCT, INSPECT, INSERT, ASSEMBLE, SELECT.
   SKETCH: CREATE, MODIFY, CONSTRAINTS, CONFIGURE, INSPECT, INSERT, ASSEMBLE, SELECT, FINISH SKETCH.
5. Left: BROWSER (document settings, named views, origin, sketches...), COMMENTS at the bottom.
6. Right top: ViewCube. Sketch mode: SKETCH PALETTE panel on the right.
7. Bottom centre of the view: navigation bar (orbit, look at, pan, zoom, fit, display settings,
   grid and snaps, viewports).
8. Bottom: timeline with playback buttons on the left, settings gear on the right.

Menus list items with an icon, the label, and the shortcut right-aligned (Extrude `E`, Hole `H`,
Press Pull `Q`, Fillet `F`, Move/Copy `M`, Align `A`, Delete `Del`, Line `L`, Sketch Dimension `D`).
Unavailable items are greyed out. Separators group related commands.

## Decisions

- **Icons are original** (`tools/fission180/make_icons.py`): same visual language (flat-shaded grey
  solids with a light-blue acted-on face, thin light sketch strokes with blue points, red
  constraint glyphs, green "create" badge), drawn from scratch. No Autodesk artwork (outline 2.5).
- Create PCB (CREATE menu) is in scope since 2026-12-23 (Luca), with the whole Electronics workspace: `parity/electronics.md`.
  (It was left out on purpose until then.)
- Omitted on purpose: Create Form (sculpt, out of scope),
  McMaster-Carr / manufacturer / TraceParts inserts (cloud catalogues; INSERT > Hardware... is
  Fission 180's offline library of standard hardware instead, parity/hardware.md), CONFIGURE group.
- Tabs not shown: SHEET METAL, PLASTIC, MANAGE. Out of scope; Luca confirmed he does not need
  them for now (2026-10-09).
- Commands Fission 180 does not have yet appear greyed out with "Not available in Fission 180 yet",
  so the menus double as a parity to-do list.
- Interim: Extrude and Revolve have separate "(Cut)" entries until the unified Fusion-style Extrude
  dialog (join/cut/intersect/new body in one) exists.
- Construct menu: all plane items open FreeCAD's datum plane dialog (pick the attachment mode
  there), all axis items the datum line dialog, all point items the datum point dialog. Each needs
  its own pre-set mode for parity.
- Mouse: FreeCAD's "Revit" navigation style = Fusion's default (middle pans, Shift+middle orbits,
  wheel zooms at the cursor). Applied while Fission 180 is on.
- Sketch editing switches FreeCAD to its Sketcher workbench; Fission 180 keeps its interface on and
  shows the SKETCH tab (`shell.py`).
- While Fission 180 is on, Fusion's single-letter keys win: FreeCAD shortcuts on the same key
  (e.g. the Sketcher's L, S, E, P constraint keys) are parked and given back when leaving.

## Done since the first pass

- Browser with Fusion's structure (browser_ui.py), marking menu (marking_menu.py), Press Pull,
  Extrude, Change Parameters, Construct presets, draggable timeline marker, ViewCube colours,
  3D Print.
- Create Sketch: origin plane squares (coloured by axis and labelled since view-3) light up
  under the mouse; click one or a flat face and the sketch opens (sketch_ui.py). No
  attachment pop-ups.
- Extrude: closed sketch profiles are shaded and light up under the mouse; click inside one, or
  click a flat face of the part. Blue drag arrow.
- Starting a command finishes the one in progress (as in Fusion) instead of doing nothing.

## Known gaps (next passes)

- Marking menu slot order is a guess (needs a screenshot of Fusion's right-click menu),
  except OK and Cancel while a command is open: Autodesk's marking-menu help puts OK on the
  drag-right gesture (3 o'clock) and a forum answer Cancel at 9 o'clock, so Fission 180 shows
  them there (2026-10-13; they were at the top and in the list before).
- ViewCube: see the ViewCube section below for what is still unconfirmed.
- (Document tabs: at the top since 2026-10-16, see "Keyboard shortcuts, pins, document tabs".)
- Sketch Palette: FreeCAD's sketch task panel, restyled; Fusion's palette options differ.
- Command dialogs appear in the Tasks dock on the right; Fusion shows floating dialogs.
- Extrude picks a whole sketch (all its closed regions), not one region of it as Fusion can.
- Origin plane squares are only drawn while Create Sketch waits; Fusion shows them on demand from
  the browser too.
- (Timeline: drag-to-reorder, suppress and groups are built, groups dragged as a whole since
  polish-2: `parity/timeline-browser.md`.)
- Menu icons are 16 px (Fusion about 20 px); COMMENTS panel and "Unsaved" banner not done.

## Keyboard shortcuts, pins, document tabs (2026-10-16, Luca's list)

Luca: "There should be a way to change the keybinds of each tool", "there should be a way to
pin tools to the toolbar", "the toolbar where open documents sit should be at the top. like
fusion". Code: `shortcuts_core.py` and `ribbon_pins.py` (the rules, no Qt, unit tested),
`command_options.py` (the menu and the dialog), `ribbon_ui.py`, `doc_tabs.py`,
`preferences_ui.py` (Keyboard page). Scenarios `ribbon_customize` (57 checks) and
`doc_tabs_top` (17).

| Fusion | Source | Fission 180 |
|---|---|---|
| A command in a panel's drop-down has a three-dot button; its menu: Pin to Toolbar, Pin to Shortcuts, Change Keyboard Shortcut | Autodesk (blog on keyboard shortcuts; forum "Customizable Keyboard Shortcuts") | A small "..." button at the right of every command row in the ribbon drop-downs (and a right-click on the row): Pin to Toolbar / Unpin from Toolbar, Pin to Shortcuts / Unpin from Shortcuts, Change Keyboard Shortcut... |
| Pin to Shortcuts: the command shows in the box S opens (Fusion's shortcuts box), above its search; the same menu unpins it | Autodesk (as above) | Since 2026-12-18 (`shortcut_pins.py`, the rule, unit tested; `search_ui.py`, `command_options.py`): pinned from a ribbon row's options or a right-click on a row of the command search (S). As Fusion draws them: their icons in the box's top row, above the search field, in the order they were pinned; the tooltip names each (and its key); a click runs it; one that cannot run now is greyed, its tooltip says why and a click says so in the box (the search's greyed rows' rule); a right-click on an icon unpins it. Per workspace (**Guess**: Fusion's box offers the workspace's commands; Fission 180's search lists only those): Design's pins are not in Manufacture's box. Kept in the user's settings (`Mod/Fission180/Search/Shortcuts`). Scenario `search_pin_shortcuts` |
| Change Keyboard Shortcut: press one key with optional Shift / Ctrl / Alt; blank = no key; Reset = the default | Autodesk (forum) | Same dialog: one key with modifiers (a chord is refused), Clear = no key, Reset = the default key. Saved in `<user data>/Fission180/shortcuts.json` and bound at once. |
| A key another command has: the dialog names that command; you can override (it loses the key) | Autodesk (forum) | Same: "X is the key of Fillet. Override gives it to ... and takes it away from Fillet."; OK becomes Override. FreeCAD's own menu commands on a key Fission 180 uses are parked while Fission 180 is on (as before) and given back when it is off. |
| No list of all shortcuts | Forum (users asked for one) | Beyond Fusion: Preferences > Fission 180 > Keyboard lists every command and its key, with a search box, Change (double-click a row) and Reset All Shortcuts. |
| Shown keys | Autodesk | The keys shown in the drop-downs, tooltips and command search follow the changes. The keys a mode handles itself (sketch letters, 1/2/3 selection filters) stay fixed. |
| Pin to Toolbar: the command's icon is added to its panel's row of big icons; Unpin from the same menu | Autodesk (blog), Forum | Same, per tab and panel, remembered (`Mod/Fission180/Ribbon/Pinned`); a right-click on a pinned icon also offers Unpin. A command that is already a big icon shows Pin greyed. |
| Right-click on the toolbar: Reset All Toolbar Customization | Forum (it resets without asking; users asked for a confirmation) | Same, after a Yes / No question. |
| Document tabs in the application bar at the top, the active one highlighted, an x on each | Autodesk (UI overview), owner's screenshots | Same: a tab strip in the application bar in place of the plain document name. A click activates the document (or drawing / sheet), the x closes it as FreeCAD's own x did (asks to save when changed). FreeCAD's tab bar under the 3D view is hidden while Fission 180 is on and comes back when it is off. |

Gaps:
- The drop-down's own pinned section (Fusion lists pinned commands at the top of a panel's
  drop-down, above a line): not built yet; a pinned command keeps its place in the list and
  gets a big icon on the toolbar (Pin to Toolbar) or an icon in the S box (Pin to Shortcuts).
- Pins cannot be dragged into another order; they are added at the end of the panel's icons.
- Document tabs cannot be dragged to reorder or torn off into their own window.

## Origin planes, axes and turn handles (view-3, 2026-10-16)

Luca's reports after the CI #131 quick update:
- "the yellow axis selector is ugly, unruly, too big, gets in the way, and you can't tell
  which face is the x y or z. none of them are labeled. give it the red green blue of all the
  rest of the axis and make it smaller. and label them."
- "maybe add a visual wheel of where its snapping and the angle its at" (angle snapping at
  0 / 45 / 90 / 135..., always on, Ctrl = free: his choice when asked).

| Behaviour | Source | Fission 180 |
|---|---|---|
| Origin planes in the axis colours: a plane in the colour of the axis it faces (XY blue, XZ green, YZ red), see-through, brighter with a thicker outline under the mouse, a label "XY" / "XZ" / "YZ" at the corner away from the part | Luca (Fusion draws its origin planes in one colour and unlabelled: beyond Fusion) | `origin_look.py` (colours, sizes, labels; unit `test_origin_look`), used by Create Sketch's `PlanePicker` and every tool that reuses it (Construct, Section, Draft, Insert, the patterns' Mirror Plane, Align / Split / Silhouette / Replace Face, the primitives, the surfaces) and by the Mesh plane cut's squares. Scenario `view_origin_planes` |
| Small squares like Fusion's (Luca 2026-10-18, with a picture of Fusion's Create Sketch: "make it small like that, but keep the color") | Luca's picture; pixel size and "same size whatever the zoom" **Guess** | Each square lies in the + quarter of its plane, 10 % of its side off the axes, about 120 px on the screen (`origin_look.SCREEN_SIDE`), redrawn when the zoom changes, and stays there like Fusion's (Luca 2026-10-19 chose "Fixed, like Fusion" after a day of squares that moved beside the part). A plane picked in the browser (Origin > XY) counts as its square, in every command that shows the squares. The squares are drawn over the part (the arrows' layer: no flicker with faces in their planes), but the part under the mouse takes the hover and the click, a square only beside the part (Luca 2026-10-20: a face clicked through a square must be the face). Scenario `origin_squares_small` |
| Origin axes labelled X / Y / Z in red / green / blue | Luca | Revolve's and Construct's axis lines (`revolve_ui.AxisPicker`) and the patterns' (`pattern_ui.AxisPicker`) carry a label on their + half; the patterns use the shared colours |
| Turn handles snap to 0 / 45 / 90 / 135 / 180 ... | Luca (Fusion: rotation increments depend on the zoom, no fixed 45 / 90 snap: Forum, [Smallest rotation unit too large](https://forums.autodesk.com/t5/fusion-support-forum/smallest-rotation-unit-too-large/td-p/11811166)): beyond Fusion | `angle_snap_core.py` (unit `test_angle_snap_core`): the angle is pulled onto the nearest multiple of 45 degrees when the hand is within 6 px of it along the ring as drawn (between 1 and 4 degrees); **Ctrl held: free**; Incremental Move (navigation bar) on: its steps instead. Every turn handle: Move's triad turns and Rotate handle, Revolve, the taper and Draft discs, Plane at Angle, Section, Emboss, the Mesh plane cut, the patterns' angle handle, Insert's and Decal's turn handles. A disc (Coin dragger) keeps the snap at the release too |
| A protractor wheel while a turn handle is held | Luca: beyond Fusion | `protractor.ProtractorRing`: a ring in the plane the handle turns in, a tick every 15 degrees (longer at every 45, longest at every 90), the tick the angle sits on lit yellow, a dashed needle at the current angle and the angle as text ("90.0 deg"); gone when the handle is let go. Scenario `view_angle_snap` |

The sketch's Rotate: Fusion has none of its own (Move/Copy turns sketch curves). Fission 180's
sketch Move/Copy (`sketch_move_tool.py`) turns them with the same snap and protractor
(`protractor.snap_angle`: 45-degree steps by itself, Ctrl held = free) or the Angle typed. The
command search (S) offers "Rotate (Move/Copy)" (`Fission180_SketchRotate`: Move/Copy started on
Rotate) in place of FreeCAD's Rotate / Polar Transform (`Sketcher_Rotate`, whose angle snapped
only with Ctrl held, 5-degree steps), which it no longer lists (`search_ui.REPLACED`; scenario
`sketch_rotate_search`, 2026-12-18). The 45-degree snap of sketch lines is the sketch area's
(sf/sketch-3).

## Drag handles: one look and one screen size (2026-10-18, branch `sf/arrows`)

Every drag handle in Fission 180 is drawn by `handle_look.py` with the sizes and colours of
`handle_look_core.py` (unit `test_handle_look_core`), in pixels under FreeCAD's SoShapeScale,
in FreeCAD's 3D-annotation pass (over the part, with its own depth so a cone never shows its
far side through its near side). Details and the Fusion picture they follow: parity
`extrude-presspull.md`, "The drag arrow and the taper disc".

| Handle | Fusion | Fission 180 | Source |
|---|---|---|---|
| Distance arrow (Extrude, Press Pull, Hole, Fillet, Offset Plane, Section, Shell, primitives ...) | Small blue arrow, light outline, one screen size | 32 px, blue, 1.5 px light outline, lighter when hot | Luca's picture; sizes **Guess** |
| Angle handle (taper, Revolve, Draft, Plane at Angle, Section, Emboss, patterns, Insert / Decal turn) | Small white disc with a dark dot on a thin light arc | 19 px disc facing the viewer, dark dot, grey rim; light arc | Luca's picture; sizes **Guess** |
| A point slid along a path (Plane Along Path, Sweep / Pipe distance) | (a ball) | 14 px blue ball, light outline | **Guess** |
| Move / Copy manipulator | Axis-coloured arrows and turn handles, one screen size | Arrows 96 px from the centre in X red / Y green / Z blue, turn arcs at 0.6 of that with an axis-coloured disc; yellow when hot | **Guess** (Fusion's triad, sizes guessed) |
| Size on the screen | The same whatever the part or the zoom | Same (scenario `handle_size`) | Luca |

## Value fields: a formula of the wrong kind (2026-10-14, gaps work)

Fusion's formulas carry units and a field takes only its own kind: a length parameter typed
into an angle field (or an angle into a distance, a length into a count) is an error, and a
formula without a unit counts in the field's unit. Sources: **Autodesk** API "Understanding
Units in Fusion" (expressions carry units and must match what the value expects); **Forum**
(Autodesk's community manager: "Fusion's equation is indeed unit sensitive", the usual fix for
a unitless field is to divide by 1 mm). **Guess**: the wording of the message.

Fission 180 took the bare number before: "gap" (12 mm) typed as a draft angle made a 12 degree
draft. Now every field fed by `preview.FormulaInput` (Extrude's distances, tapers and wall
thicknesses, Revolve's angles, the patterns' distances, angle and quantities, Draft, Shell,
Press Pull, Section, Pipe, Scale, Construct, Thread, Hole, the primitives) refuses it in the
dialog like a typo: "'gap' is a length, not an angle. Type an angle, for example 30.", and the
preview keeps the last good value (`extrude.check_kind`; Construct's OK waits, tested).
"gap / 1 mm" (no unit) is 12 degrees.
Fillet / Chamfer already refused it (`blend_field`). Scenario `gaps_formula_units.py`.

## A design in inches, everywhere (2026-12-22)

Every dialog, message and AI answer of a design in inches was looked at in one walk; the rules
that came out of it (`design_units.py`, `design_units_core.py`):

- A new step's starting lengths are round inches (`start_length`: 1 mm is 0.04 in, 2 is 0.08, 3 is
  1/8, 5 is 1/4, 10 is 1/2, 25 is 1): **Guess**, Fusion's own numbers for each dialog in inches were
  not found. Boxes and arrows show and step thousandths, and what is shown is what is held.
- Messages are written in mm in the code; a dialog's labels turn them into the design's units
  (`follow_in_labels`), `commands.tell` too. Sheets of paper keep mm.
- A box that is no `DistanceField` is a `length_spin.LengthSpin` (a feedrate: `InchFeedBox`): mm
  with the code, the design's unit with the person.
- The first sheet metal and plastic rules of a design in inches are "Steel (in)", "Default (in)".
- A flat pattern's DXF is in the design's units, a drawing's in the drawing's (**Forum**).
- The AI's numbers are mm; its texts without a unit ("1 1/2") are the design's units, in points and
  selectors too. Answers keep mm and add what the person reads.
- Checks: `golden/runner.py` with inch=True (the same part in inches: volume, box, faces; saved, opened,
  to mm and back), `headless/ai_inch_check.py` (every AI tool's example the same way), the
  scenarios `dialogs_inch_*` (texts and starting values of every dialog) and `inch_drags`.
- Open: FreeCAD's Hole gives clearance and tap diameters rounded to 0.1 mm (up to 0.002 in from
  ASME's); the material editor's density stays g/cm³.

## ViewCube (2026-10-12)

Fission 180 draws its own cube (`viewcube.py`: shape and camera maths, no Qt; `viewcube_ui.py`:
the widget). FreeCAD's NaviCube is switched off while Fission 180 is on (`ShowNaviCube` in
`theme.VIEWER_SETTINGS`) and comes back when you leave Fission 180. Scenarios:
`viewcube_click`, `viewcube_drag`, `viewcube_arrows`, `viewcube_home`, `viewcube_menu`.

Matches Fusion (Autodesk sources, see the research report):
- Top-right corner of every 3D view, fixed size, Z up (FRONT looks at the XZ plane).
- 26 click targets: a face turns the view straight onto it, an edge halfway between its
  two faces, a corner to the isometric view. The turn uses FreeCAD's camera animation
  (on/off and its length are FreeCAD's "UseNavigationAnimations" / "AnimationDuration").
- Dragging the cube orbits the model with the same constrained (turntable) orbit as
  Shift + middle-drag: turns about Z, tilts, never rolls. A click that moves up to 5 px is
  still a click.
- House icon: Go Home. Home belongs to the design (document `Meta`, key `Fission180Home`,
  saved in the file); without one: the isometric view from front-right-top, fitted. Also
  right after a pan or zoom at the Home direction with FreeCAD's animation on (the model
  ends centred; review fix 2026-10-13).
- Arrow clicks add up: a second click while the view is still turning (a normal
  double-click, 150 ms) turns on from where the first one is going.
- Right-click: Go Home; Orthographic / Perspective / Perspective with Ortho Faces (the
  navigation bar's Camera choice, the same setting); Set Current View as Home > Fit to View
  / Fixed Distance; Reset Home. Ctrl+Alt+V shows or hides the cube (remembered).
- X/Y/Z triad in red/green/blue.

Unconfirmed (check in real Fusion, research report checks 4 and 5), Fission 180's guess:
- Four triangles (90 degrees to the next face) and two curved arrows (turn the picture 90
  degrees) while a face is seen straight on: Autodesk Inventor's set; no Fusion page
  confirms them. They turn literally, so from TOP the left triangle shows LEFT lying on
  its side (Z pointing right), like Inventor.
- TOP always comes with +Y up and BOTTOM with -Y up, whatever view you come from
  (FreeCAD's convention); Fusion may keep the nearest roll instead.
- Default Home corner front-right-top (one forum post claims top-right-back).
- Nothing snaps when a drag ends.
- Idle see-through 55 %, hover blue `#6fb7f0`, label font and colours, the triad at the
  lower left of the cube, the house at its upper left: Fission 180's own look.
- Go Home turns first, then fits (Fit to View) or jumps to the stored zoom and position
  (Fixed Distance); Fusion probably does it in one move.

Set Current View as Front / Top, Reset Front (2026-12-22): the cube is turned against the
design's axes (a rotation in the document's Meta: `front.py` is the one place that answers what is
front); its faces, Named Views, the default Home, Constrained Orbit, the panes of Multiple Views,
the base view of a new drawing and the AI's views and pictures follow; the design's axes and
sketches do not, nor drawings already made. Not done yet: the cube is always drawn without perspective. The mouse wheel over the cube zooms the view;
clicks and right-clicks on the see-through corners of the cube's square go to the 3D view
underneath (selection, marking menu).

## Orbit (2026-10-13)

`orbit.py` (the two modes and the camera maths, no Qt, unit tested) and `orbit_ui.py` (the
drop-down, the mouse filter, the orbit-centre dot, the commands). Scenario `orbit_feel`
(67 checks with real middle-button input); `viewcube_drag`, `navigation_orbit` and
`viewer_settings_restart` cover the rest.

Matches Fusion (Autodesk sources, see the research report):
- **Orbit drop-down** in the bottom navigation bar: Constrained Orbit (default: turns about
  the up axis and tilts, never rolls, FreeCAD's "Free Turntable") or Free Orbit (tumbles,
  rolling included). One exclusive choice with a tick, remembered in Fission 180's own
  preference `Mod/Fission180/OrbitMode`. Applied as FreeCAD's `OrbitStyle` while Fission 180 is
  on; the user's own FreeCAD value comes back when Fission 180 is off (also after a quit with
  Fission 180 on, through `theme.keep_and_set` / `give_back`).
- **Double-click of the middle button**: Fit. A single middle click does nothing (FreeCAD's
  Revit style, which gives Fusion's mouse layout, would re-centre the view on the point).
- **Ctrl + Shift + middle-drag**: zoom (drag up = in).
- **The green dot** (2026-12-28, Luca: "it shows a green dot when you rotate your model. it shows
  where you are pivoting from"): from the first movement of any turn (Shift + middle-drag, a
  middle-drag in the SolidWorks preset, the ViewCube, two fingers with Shift on a touchpad, one
  finger on a touchscreen) until it is let go, a round green dot (11 px at every zoom, the
  marker colour in Neon Lights) shows the point the view turns about. That point stays on its
  pixel. See "The orbit's pivot" below.
- **Shift + a single middle click on the model**: the orbit centre goes there and its dot stays
  (clicks go through it). Every turn is then about that point. The dot and the
  centre belong to the design and go when it is closed. **Set Orbit Center** (the next click
  on the model sets it, Esc gives up) and **Reset Orbit Center** are in the right-click
  menu; both are greyed when no design is open.
- A middle press is held back until the mouse moves 4 px, so a shaky click never pans.
- The ViewCube drag follows the chosen mode and the orbit centre.

Unconfirmed (check in real Fusion), Fission 180's guess:
- Free Orbit is FreeCAD's "Rounded Arcball" (an arcball with a clean roll near the edges);
  with an orbit centre set, Fission 180's own trackball maths is used instead.
- The dot's exact shade and size ("light green", "small"), and that the dot of a centre someone set
  stays visible after the drag.

### The orbit's pivot (2026-12-28)

What Fusion does. Autodesk's sites could not be opened from the build machine: these are the
search engine's quotes of the pages.

| Fusion | Source |
|---|---|
| "a light green dot that appears when you hold Shift, press and hold the middle mouse button, and drag"; by default it is "in the center of the object you're orbiting"; Set Orbit Center and Reset Orbit Center are in the marking menu | [Autodesk help, Customize your experience](https://help.autodesk.com/cloudhelp/ENU/Fusion-GetStarted/files/GUID-E8541F92-A2DA-4CBF-A708-5374679B3F35.htm) |
| By default "the center of the bounding box around the component group" | [Autodesk support, How to change or reset the orbit pivot center point](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/How-to-reset-the-orbit-pivot-point-in-Fusion-360.html) |
| "If the model is entirely on screen, the orbit point is the middle of the design. If the model is partially off screen, the orbit point is the nearest point to the camera." | [Autodesk support, Unable to orbit around selected point](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Fusion-360-fails-to-orbit-around-selected-point.html) |
| Partly off screen: "automatically whatever is directly under the mouse cursor" (an Autodesk engineer, as the plan then); "the nearest object to the mouse cursor" (a user); after a pivot of one's own only Reset brings these two back | [Forum: fix the orbit pivot point behavior](https://forums.autodesk.com/t5/fusion-design-validate-document/please-fix-the-orbit-pivot-point-behavior-sooner-rather-than/m-p/6005378), [Forum: pivot point](https://forums.autodesk.com/t5/fusion-design-validate-document/pivot-point/td-p/5486975) |
| The dot and a pivot of one's own can be switched off (Preferences > General > Enable camera pivot) | [Autodesk support, Option to disable the orbit pivot point](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Option-to-disable-the-orbit-pivot-point-which-viewed-as-a-small-green-dot-when-orbiting-in-Fusion.html) |
| A pivot of one's own "will not work with the View Cube" | the second page above |

Fission 180 (`orbit_ui.default_centre`), chosen when a turn starts and kept until it ends:
1. the orbit centre someone set;
2. all of the design is on the screen (its box, 5 % of the window over is allowed): the middle
   of that box. In a sketch with no body shown, the middle of what is drawn;
3. else the point of the model under the pointer. For "partially off screen" the two sources
   differ; the engineer's words and the users' agree on the pointer;
4. nothing there (or the ViewCube is dragged): the model in the middle of the window, else that
   place at the design's depth (**Guess**).

Different on purpose: a centre someone set works with the ViewCube too. Not built: a switch for
Enable camera pivot. A 3D mouse is FreeCAD's own (it moves the view about the middle of the
window, without the dot). A click on the ViewCube shows no dot (nobody holds the model).

How: FreeCAD turns the view as before, so each drag feels as it did; the camera is then moved so
that the pivot is on its pixel again, before anything is drawn (`Turn.hold`). The dot is one node
beside the design's scene, not in it: what the graphics card keeps of each body stays good, and
pictures (Capture Image, videos, previews), a Fit and the headset never have it. The design's box
is the one Coin keeps anyway: no object is looked at (0.5 to 6 ms on a design of 2,500
objects). Scenario: `orbit_pivot_dot`.

Known limits: Shift + middle click on sketch geometry inside an open sketch sets nothing
(FreeCAD reports no object for edit-mode geometry; a body face works). With two views of
one design the dot is drawn only in the view where it was set, the centre applies to both.

## Navigation bar (2026-10-14)

The bar at the bottom centre of the view (`navbar_ui.py`, entries in `ribbon_config.NAV_BAR`):
Orbit (see above), Look At, Pan, Zoom / Zoom Window, Fit, Display Settings, Grid and Snaps,
Viewports. Code: `nav_core.py` (choices and maths, no Qt, unit tested), `navigate_ui.py`
(Pan, Zoom, Zoom Window), `display_ui.py`, `grid_ui.py` + `increments.py`, `viewports_ui.py`.
Scenarios: `navbar_display` (71 checks), `navbar_grid` (55), `navbar_viewports` (57), plus
`viewcube_menu` for the shared Camera choice. The choices are remembered (preferences
`Mod/Fission180/Display` and `Mod/Fission180/Grid`, Object Visibility excepted); the test
harness puts them back to the defaults before every scenario.

Source column as in `inspect-analysis.md`: **Autodesk** (help or API, through search
excerpts), **Forum** (Autodesk Community, tutorials), **Guess**.

| Fusion | Source | Fission 180 |
|---|---|---|
| Pan: the hand; drag with the left button moves the view; until Esc | Autodesk (Pan moves the view parallel to the screen), Guess (Esc) | Same; the model follows the pointer exactly. Esc, a right click or another command ends it. While it runs the left button picks nothing. |
| Zoom (drop-down): Zoom, Zoom Window | Autodesk | Zoom: drag up = in (160 px halves the view), until Esc / right click. Zoom Window: drag a box, what is inside fills the view, then the command ends. |
| Display Settings > Visual Style: Shaded, Shaded with Hidden Edges, Shaded with Visible Edges Only (default), Wireframe, Wireframe with Hidden Edges, Wireframe with Visible Edges Only | Autodesk | Same six, every 3D view. Hidden edges are drawn dashed and lighter where something is in front of them; the two hidden-line wireframe styles fill the faces with the background colour (FreeCAD's own Hidden Line draws every triangle's edges). |
| Environment: Theme (default), Photo Booth, River Rubicon, Dark Sky, and Infinity Pool, Grey Room, Tranquility Blue ("legacy") | Autodesk ([Navigation bar reference](https://help.autodesk.com/cloudhelp/ENU/Fusion-GetStarted/files/GS-NAVIGATION-BAR.htm), search excerpt) | Same names. Each has a background gradient and lamps of its own (`lighting_core.RIGS`: 2 to 5 lamps standing still in the design, one beside the camera), Fission 180's own numbers; Theme keeps FreeCAD's lamps. |
| (Render workspace) Environment Library: Cool Light, Grid Light, Rim Highlights, Soft Light, Sharp Highlights, Warm Light | Autodesk ([Change environment settings](https://help.autodesk.com/cloudhelp/ENU/Fusion-Render/files/GUID-0A159555-E362-4150-AE4F-E9E1308FEF40.htm)) | In the same Environment menu (Fission 180 has no Render workspace). Not Grid Light: it is the reflection of a picture of lamps. |
| Effects: Ground Plane, Ground Shadow (bodies' shadow on the ground), Ground Reflection, Object Shadow (bodies' shadow on other bodies), Ambient Occlusion (shading by how open a place is), Anti-Aliasing | Autodesk ([Fusion preferences reference](https://help.autodesk.com/cloudhelp/ENU/Fusion-GetStarted/files/GUID-878489CD-3A23-4303-8450-C2F4F8E410B1.htm), search excerpt) | All six, off at first. Ground Reflection switches the Ground Plane on with it and goes with it. Ground Shadow works without the plane too (in Fusion the plane carries it). On a slow graphics card Object Shadow, Ambient Occlusion, Ground Reflection and Anti-Aliasing are left out while the view turns and come back 0.2 s after it rests. |
| Ground Plane Offset: moves the ground up / down | Autodesk | A slider under the bar: 0 = touching the model's lowest point, 100 = the model's size (its diagonal) below it. Ground Shadow and Ground Plane move with it. |
| Object Visibility: Show All, Origins, Analysis, Joints, Joint Origins, Sketches, Construction Planes / Axes / Points, Canvases, Mesh Bodies | Autodesk (API ObjectVisibility) | Same kinds. A hidden kind is neither drawn nor clickable; the browser eyes stay as they are. Show All shows everything (or hides everything when all are shown). Not remembered (it belongs to this session). |
| Camera: Orthographic, Perspective, Perspective with Ortho Faces | Autodesk | Same, every 3D view, and the same choice as the ViewCube's right-click menu. Perspective with Ortho Faces: orthographic while the view looks straight at a face (after a ViewCube face click, Top / Front ...), perspective otherwise. Default Orthographic (see gaps). |
| Grid and Snaps > Layout Grid | Forum | A grid on the XY ground in the 3D views, light major and darker minor lines. Adaptive: about six major lines across the view, the spacing a 1-2-5 step that changes with the zoom. Default off (see gaps). |
| Layout Grid Lock | Forum | The adaptive spacing stays as it is while zooming. |
| Snap to Grid | Forum | The same setting as the Sketch Palette's Snap (new sketch points snap to the sketch grid). |
| Grid Settings: Adaptive / Fixed, Major Grid Spacing, Minor Subdivisions | Forum | Same dialog values; they go to the layout grid and to the grid of every sketch (the open one at once, every sketch opened later). |
| Incremental Move, Set Increments (linear, angular) | Forum | While on, dragging a handle goes in steps: the blue distance arrows (`taskui.ArrowDragger`, `handles3d.LinearHandle`: Extrude, Press Pull, Fillet, Hole, Offset Plane, Section ...), the angle handles made through `handles3d.angle_handle` (Section, Plane at Angle, Emboss) and Move/Copy's arrows and rings. Defaults 1 mm and 15 deg (Guess). Typed values are never rounded. |
| Viewports: Single View, Multiple Views (Shift+!) | Forum | Multiple Views: four panes, Top, Front, Right and the 3D view that was there; Shift+1 switches it on and off. A click in a pane makes it the active one; each pane has its own camera and ViewCube. |
| Two views side by side / one above the other | Guess (the brief's list; these names are SolidWorks', no Fusion source) | Two Views Horizontal and Two Views Vertical: the 3D view and Front. |

How it maps onto FreeCAD: visual styles are FreeCAD's per-view draw styles (`setOverrideMode`:
As Is, Flat Lines, Shaded, Wireframe) plus Fission 180's own Coin nodes (hidden edges through a
`SoDepthBuffer` with function GREATER, background-coloured fill faces, both on the very points FreeCAD draws the body from); environments are
the view's background (`setGradientBackground` / `setBackgroundColor`); Object Visibility puts a
draw-style and pick-style override at child 0 of each hidden object's root node; the camera
is `view.setCameraType` (a timer watches the view direction for Perspective with Ortho Faces);
the extra panes are `Gui.Document.createView("Gui::View3DInventor")` shown frameless and tiled
in the main window's MDI area (sub-window mode), Single View closes them and puts the tabs
back; Pan / Zoom / Zoom Window edit the camera node directly from a Qt event filter.

Gaps (not built, and why):
- **Lit by lamps, not by a picture.** Fusion's environments light the model from a picture all round
  it, which also shows in shiny faces. Here each is a few lamps by numbers. A chrome part that mirrors its
  surroundings, soft reflections and per-pixel highlights on big flat faces need FreeCAD's face drawing
  (`SoBrepFaceSet`, C++) to take a shader and an environment picture: a full build.
- **Effects** (`view_effects.py`, `view_effects_gl.py`: OpenGL steps in the view's outer scene, so VR, exports
  and picking never meet them): no effect on arrows and handles (FreeCAD draws them after the picture is
  done; they stay jagged under Anti-Aliasing in a view opened without it), see-through bodies cast no
  shadow and get none, a section's cut face is missing in the reflection. Not on phones and tablets.
- **Ground Shadow** is the bodies' outline projected straight down (a flat soft shape), not a
  light-dependent shadow.
- **Defaults kept from FreeCAD:** the camera starts Orthographic and the Layout Grid off.
  Fusion probably starts Perspective with the grid on (Guess); switching the default would
  change every existing scenario's picture and clicks. One click in the menu changes it, and
  the choice is remembered.
- **Viewports:** the panes are equal and cannot be resized by dragging the border (Fusion's
  quad view can, per a blog); no "synchronize views" (no source found). While several panes
  are shown the document tabs are hidden; views of other open designs wait behind until
  Single View.
- **Incremental Move** does not yet step Extrude's taper angle, Revolve's own angle handles,
  Primitives' arrows, Pattern's turn handle and Hole's point (each command's own handle
  class, in other areas).
- The colours and lamps of each environment, how dark the effects are, the grid colours, the 1-2-5
  spacing steps and the increments' defaults need a look at real Fusion.

## Nothing stays held (bug hunt with real input, 2026-12-18)

`hunt_navigation` drives the view through the X server (`x_input`), as a person's mouse and
keys arrive, and checks after each case that nothing is left behind (the plain arrow, no
button or key down, no popup) and that the view works as at the start (a middle-drag pans,
Shift + middle-drag orbits, a click replaces the selection). Fixed on the way: a dialog that
opens in the middle of a middle-drag, a selection box, or a Pan / Zoom Window drag takes the
mouse and the release never reaches the view; the drag now ends at the next move with the
button really up, and FreeCAD gets the release it missed (before: moves were swallowed and
FreeCAD's pan pointer stayed; or FreeCAD went on holding the left button and middle-drags did
nothing; or Pan's closed hand and Zoom Window's box stayed on the screen). Found fine: the
wheel zooms about the pointer; Ctrl held over the marking menu and Shift over the ViewCube's
menu, both let go while the menu is open; a pan and a selection box ended outside the window
or over the browser; Ctrl let go in another window; a ViewCube drag ended outside the window;
Named Views kept through save and open. `select_other_then_project` covers the Select Other
list (the same kind of bug, fixed the same day).

### Second pass (2026-12-18, `hunt_navigation_2`, real input)

Checked with the real pointer and fine: the ViewCube's faces, edges, corners, the four
triangles and two curved arrows at FRONT, the house; Section Analysis (a middle-drag pans and
Shift + middle-drag orbits while the cut shows, Esc leaves no cut); the VIEW workspace's full
screen (navigation works, Esc gives the window back as it was); fine wheel steps (eight
eighth-notches zoom as one notch, a step at a time) and a touchpad's small scrolls (pan in
small even steps); display settings through save, close and open (they are Fission 180's
preferences, not the design's; Object Visibility holds for the session); the camera a design
was saved with comes back when it is opened (FreeCAD keeps it in the file).

Fixed on the way:
- **Look At** with nothing selected did nothing (FreeCAD's Align to Selection); it now waits
  for a click: a face or a plane, and the view turns straight onto it (the click selects
  nothing); in a sketch a click on nothing turns the view onto the sketch (`look_at_ui.py`).
  **Guess**: Fusion's Look At asks for a face when nothing is selected; the click on nothing
  in a sketch is Fission 180's own.
- **Each design tab keeps its selection**: FreeCAD's click clears the selection of every open
  design, so picking in one tab emptied the others. A design going to the back keeps its
  selection; coming to the front with it lost, it gets it back (`selection_ui._tab_changed`).
- **The Layout Grid on a design opened again**: it was not drawn until the view moved (the
  design kept its name and its saved camera: the grid's watch saw nothing new).

For Luca to check in Fusion: whether Go to View (a named view) restores the camera type
(Fission 180 restores the saved camera, perspective or orthographic, whatever the Camera
setting says); whether Fusion opens a design at the camera it was saved with (Fission 180
does, as FreeCAD); whether Fusion keeps the display settings per design or for the app.

## Look, FreeCAD's own tools (2026-10-19, Luca's list on `sf/home-cloud-ai`)

| Fusion | Fission 180 |
|---|---|
| Fusion's default is a light (white) interface; a dark theme can be chosen in Preferences. | Fission 180's own default is dark. **Preferences > General > Look**: Dark (Fission 180's own) or Light (white, like Fusion's default); Home has a **Preferences** button. The switch is live: the window's style, Fission 180's panels (their own style sheets are translated colour by colour, `theme.translate`), the icons (light strokes drawn dark grey, grey solids a step darker: copies in `<user data>/Fission180/icons-light/`), the 3D view's background and the sketch colours (fully defined curves black, a light grid). A few icons of FreeCAD's own menus change at the next start. Light palette: `theme.LIGHT` (Fission 180's own choice; Fusion's exact colours are not published). |
| No equivalent (Fusion is closed). | **UTILITIES > FREECAD > FreeCAD Tools** (also the app menu, and the File menu): FreeCAD's workbenches (Part Design, Part, TechDraw, FEM, CAM...). Choosing one switches to FreeCAD's own interface with all its menus and toolbars; the open designs stay open (they are FreeCAD documents). A **Back to Fission180** bar at the top returns (FreeCAD's own workbench list has Fission 180 too). Luca: "there should be a way to passthrough FreeCADs tools and workflow", so a gap or bug of Fission 180 never stops a project. **Beyond Fusion.** |

Tests: scenarios `look_light.py` (Home > Preferences > Look: Light and back to Dark: style,
3D background, sketch colours, icons, Home and the AI panel) and `freecad_tools.py`
(UTILITIES > FreeCAD Tools > Part Design, FreeCAD's interface with the design open, Back to
Fission 180, the app menu).

Known: FreeCAD's right-hand overlay (where the Tasks panel with the command dialogs floats
over the 3D view) draws a thin frame. It shows while a command dialog is open, and all the
time while a panel of Fission 180's own is docked on the right (the AI panel): FreeCAD gives
the overlay a style sheet of its own (`overlay:...qss`), which Fission 180's does not override.


## Wave 7 (2026-11-11): the book parity report, shell (`sf/book-shell`)

Sources of the Fusion column: **Autodesk** = Autodesk help / blog / support pages (read
through search excerpts: the sandbox cannot open autodesk.com), **Forum** = Autodesk
Community answers, **Book** = *Mastering Autodesk Fusion, 2nd ed.* as the parity report quotes
it, **Guess** = what a Fusion user would expect, not confirmed.

| Fusion | Source | Fission 180 |
|---|---|---|
| A new design opens on the Home (isometric) view, a grid on the ground with the origin in its middle. | Book ("white grid with the Origin dot in the middle, home (isometric) view"); Forum (Layout Grid is a setting of its own, separate from the Sketch Grid) | **Home > New design, the "+" beside the design tabs, the New button and Ctrl+N** all make the same design (`home_ui.new_design`, command `Fission180_NewDesign`): its first body and Origin folder, the Home view, the origin in the middle of a view about 150 mm high (`view_fit.show_new_design`), nothing to undo, not marked changed. **Layout Grid is on by default** (`grid_ui.DEFAULTS`): major and minor lines, a red line along X, a green one along Y, a dot at the origin; while a sketch is edited the sketch's own grid stands in for it (Guess: one grid at a time). The canvas stays Luca's dark look (light with Preferences > Look: Light). FreeCAD opened a scripted document looking straight down at nothing. |
| Grid Settings: Adaptive / Fixed, Major Grid Spacing, Minor Subdivisions, **Reference Numbers**. | Book (the option's name); Guess (numbers along the axes; off by default) | **Reference Numbers** box in Grid Settings: the distance from the origin written at the major lines along the grid's X and Y lines (every 2nd, 5th... when there would be more than 40). |
| Fit (F6) frames the model. | Autodesk (Fit in the navigation bar); Book | `Fission180_Fit` (F6, the navigation bar, the marking menu, a double middle click, the ViewCube's Home with Fit to View): the design; in an open sketch the sketch's own curves; a design with nothing in it: the origin in the middle. The layout grid sits in FreeCAD's `SoSkipBoundingGroup`, so no fit frames it (each Fit had doubled the view: 24 m after a few). |
| Toolbar, Solid tab: CREATE, AUTOMATE, MODIFY, ASSEMBLE, CONFIGURE, CONSTRUCT, INSPECT, INSERT, SELECT. | Book (ASSEMBLE after MODIFY); Autodesk blog (Create, Modify, Assemble named in that order) | CREATE, MODIFY, **ASSEMBLE**, CONSTRUCT, INSPECT, INSERT, SELECT (AUTOMATE and CONFIGURE are left out on purpose, see Decisions). |
| The sketch's MODIFY menu ends with Change Parameters. | Book | Added (the same entry as SOLID > MODIFY). |
| Workspaces: Design, Generative Design, Render, Animation, Simulation, Manufacture, Drawing. | Autodesk help "Workspaces"; engineering.com | Design, (Animation: its builder's line), Simulation, Manufacture, Drawing, in that order. Render and Generative Design are out of scope. **Electronics** (Fusion opens it with a document, not from this menu) is in scope since 2026-12-23: `parity/electronics.md`. |
| A "+" at the end of the design tabs opens a new design. | Book | The `+` right after the last tab (`ribbon_ui.new_tab`). |
| The profile button at the top right holds Preferences. | Book; Guess (no account in Fission 180) | A profile button at the far right; its menu has **Preferences** only. The application menu's Edit > Preferences opens Fission 180's Preferences too; FreeCAD's own Preferences stay under UTILITIES > FreeCAD Tools (in FreeCAD's interface). |
| Preferences > General: Default modeling orientation; User Language. | Book | "Default modeling orientation" moved from General > Design to **General**. **User Language** lists the computer's language first, then the 13 that Fission 180 has; for one that no native speaker has checked it says so, with a button to the guide. |
| Browser: a slow second click on a name renames it; a double-click on a sketch edits it; a component is activated with its radio button. | Forum ("click-wait-click (not a double-click mind you) renames bodies, sketches, etc."; "a double-click on the component's name turns the name blue but doesn't activate rename"); Autodesk help "Activate a component" (the radio button); Book ("double-click Body1" to rename) | The slow second click renames (since 2026-11-02). **A double-click on a body's name renames it too** (the book's step; Fusion has nothing else a double-click on a body does); on a body's icon it makes the body the active one, as it always did (also right-click > Activate Body). Sketches and components as before (edit, activate). |
| Document Settings > Units: a Change Active Units button appears on hover; a double-click opens it. | Book | A blue button at the end of the Units row while the mouse is on it (tool tip "Change Active Units"); a click on the row or the button, a double-click or right-click > Change Active Units open the dialog. |
| A right-click in the browser while a command is running does not end the command. | Guess (the report: "a right-click in the browser while the Decal dialog is open cancels the dialog") | While a command's dialog is open a row's menu holds only what changes what is seen or picked: **Show / Hide, Selectable/Unselectable, Opacity Control, Find in Window** (and Show / Hide All on the design's row); none of them ends the dialog. Find in Window frames the object without selecting it (`view_fit.fit_objects`). A sketch being edited keeps the whole menu. |
| Dialog buttons show the names picked. | (Fusion shows "n selected") | A selection button keeps "&" ("Housing & Inlet Tube") and shortens a long list to the room it has ("Housing & In… + 6 more", the whole list as its tool tip): `taskui.NamesButton`. Any other button of a dialog keeps a name's "&" too, and so do the menus that list names (Move to Component, Select Other, the Out-of-Date menu). A command dialog never asks for more width than the panel (`taskui._WidthGuard`); a dialog window is never larger than the screen or partly off it (`dialog_fit.py`). |
| One recovery dialog after a crash. | Autodesk (Fusion's recovery) | FreeCAD's own "Document Recovery" is off while Fission 180 is on (`RecoveryEnabled`, with `AutoSaveEnabled`; both given back when Fission 180 is off): Fission 180's "Recover unsaved work?" is the only one. |
| Buttons are readable. | | A plain tool button in a dialog had no rule in the style sheet: the system's light button under the theme's light text, a blank square (Parameters' + and -, Save's ...). Rule `QDialog QToolButton` in `theme.py` (dark and light). The browser header's faint FreeCAD buttons are gone (its close button is Fission 180's icon). |

Tests: scenarios `book_shell_new_design`, `book_shell_dialogs`, `book_shell_ribbon`,
`book_shell_data_panel`; unit tests `test_book_shell.py`.

Still open: Fusion's "n selected" wording on selection buttons (Fission 180 shows names: an
earlier decision); the layout grid is drawn where the view looks, six view heights wide (not
endless, as Fusion's looks); "Scale entire sketch at first dimension" (a sketch preference,
not shell's).

## The program says what it is doing (2026-12-28)

| Fusion | Source | Fission 180 |
|---|---|---|
| Long work shows a progress window or the busy cursor; Compute All has a progress bar. | Forum ("Compute All Progress Bar Not Displaying") | Whatever a person starts and that takes longer than about a second: a line over the upper edge of the 3D view, in the look of the AI's working line, with a ring that turns and the seconds: "Opening Drone (12 s): reading the file, 40 %", "Finishing the sketch (6 s): step 14 of 43, Fillet3", "Extrude: working out the shape (3 s)". It goes on while the window itself cannot answer, because a small program beside the window draws it (`busy.py`, `busy_box.py`). |
| Cancel in the progress window. | Autodesk | Only where stopping works: the windows with Cancel or Stop (`progress_window.py`, `save_progress.py`) and the AI's line. This line then keeps away. |
| | Guess | Preferences > General > **Show when Fission 180 is working** (on). |

It shows for: opening and saving, a rebuild after OK, previews, the start and the finish of a sketch, Undo and Redo, the
timeline, the browser's eye and activating, switching workspaces, insert and export, Compute All, dragging a joint, getting a render ready,
Interference, Measure (also when another program measures two selected things), and an AI's call from its first moment. A freeze nobody announced says "Fission 180 is working". It takes no
click, no key and no focus, hides while another program is in front, and ends with Fission 180, also after a crash.
On the Quest and on Linux with Wayland there is no such second program: the line is a part of the window and moves only between two steps.

Tests: unit test `test_busy_core.py`, scenario `busy_line`.
