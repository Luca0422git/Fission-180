<!-- A copy of docs/fission180/vr-view.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# VR (beta)

Your design in your VR headset at **true size**, and Fission's tools in your hands: the right
controller's laser is the mouse, the left controller is a palette of menus (Luca's drafts:
`docs/fission180/vr-ui-drafts/`; the design: `docs/superpowers/specs/2026-12-11-vr-port-design.md`).
It works in all three looks (Dark, Light, Neon Lights).

**VR is a beta.** It is in every Fission 180 from 0.1.0-beta.4.5.0 (before that it was a test
version of its own, the Experimental: VR update line, which has ended). It works, but it is not
finished, and it has been tested on one setup only:

| Setup | Status |
|---|---|
| Meta Quest 3 through Virtual Desktop (its OpenXR runtime VDXR), Windows | Tested |
| SteamVR, Quest Link (Meta's PC app), Windows Mixed Reality headsets | Not tested yet: may work |
| Linux with an X11 desktop (GLX) | Runs; checked only with Monado's simulated headset (`tools/fission180/xr_check.sh`), no real headset yet |
| Linux with Wayland | Does not work (only X11) |

The first time you start VR, Fission 180 says the same in a box (**VR (beta)**) before anything
starts: **Start VR** starts it (the box does not come again), **Cancel** starts nothing.

## Trying it (Windows, Meta Quest 3, Virtual Desktop)

1. Have Fission 180 0.1.0-beta.4.5.0 or later (Help > Check for Updates). Still on a VR version
   of the old Experimental: VR line? Preferences > General > Updates > **Updates from: Fission
   180** > OK > **Update now** brings you onto the normal versions, VR included
   (`docs/fission180/quick-update.md`, "The VR line ended").
2. On the PC, open the **Virtual Desktop Streamer**. In its settings, make **VDXR** (Virtual
   Desktop's own) the OpenXR runtime, and turn on forwarding **hand tracking** to PC apps if you
   want to use your hands (the exact names depend on your Virtual Desktop version).
3. Put the headset on, open Virtual Desktop and connect to your PC. Stay on the desktop view.
4. In Fission 180, open a design.
5. Start VR: **UTILITIES > UTILITY > VR (beta)**, or the View workspace's **VR** button (the first
   time, the **VR (beta)** box: **Start VR**). Virtual Desktop switches to Fission 180's VR view.
   VR stays on when you switch workspaces.

## In the headset

**Looking and getting around**

- The design starts **at true size** in front of you. In the View workspace a floor grid of
  **10 cm squares** lies on your real floor (only there: it would fight the sketch planes while
  you build). A **10 cm ruler** stands beside the design (not in View: there only the bodies
  show), and a small **status display on the right controller** says **1:1** at true size, or how
  big the design is (for example **2.4x**): it faces you when you hold the right controller as you
  hold the left one to read its palette.
- **Something to look at** instead of the dark void: a **skybox** (gradient, vaporwave, matrix,
  geometric city; off by default). None while a green-screen colour is in use.
- Your controllers are drawn where they are, as real Quest 3 (Touch Plus) controllers, so you can
  see where every button is: the stick outside, the buttons inside, the menu button (≡) under the
  left stick, the Fission logo on the right one's system button. The trigger, the grip and the
  stick move with your fingers, what you press lights up (A, B, X, Y and ≡ keep their letters readable on the glow) and what your thumb or finger rests on
  glows softly (the controllers' touch sensors). They follow the look: the real white
  ones in Light, dark plastic in Dark, neon letters and edges in Neon Lights. The right one has a
  laser. (The model is Meta's, from the WebXR Input Profiles project, under the MIT licence.)
  ≡ > VR settings > **Controller size** (115 % unless you change it): Virtual Desktop reports the Quest 3
  controllers' grip a little off, so at 100 % the drawn ones look a bit small over the real ones.
  Virtual Desktop also reports them about 2 cm down the handle from where they are, so Fission
  moves them 2 cm up the handle when it runs through Virtual Desktop (the laser and the panels on
  the left controller move with them). If they still sit off your real ones: ≡ > VR settings > **Controller
  position**: **Lower** / **Higher** and **Back** / **Forward** move them half a centimetre a press
  (the middle buttons show how far, and a press on one puts it back).
- **Grips move the whole workspace**: squeeze one grip and move your hand; squeeze both and pull
  apart / together to zoom (and turn). Near true size it snaps to exactly 1:1 with a short buzz.
  The workspace has **weight**: it lags a little behind your hand and settles exactly where you
  put it, also after you let go (how heavy: **Smoothing** in ≡ > VR settings, Strong by default). The
  controllers themselves are never smoothed: they are always exactly where your hands are.
  With hand tracking, a pinch does the same, and that is all bare hands do: the laser, the
  palette and every click need the controllers.
- VR shows the design in front: switch documents (≡ menu or on the desktop) and VR shows the
  new one, at true size in front of you. Back on the same design after a visit to **Home**, it
  is where you left it (its zoom and place kept).
- **Big flat screens**: the Home page, a drawing, a schematic, a 2D board, the library editor and a
  spreadsheet are flat, so they show as **one big screen** in the room while their tab is in front (a
  board's **3D** view is a design like any other). No design shows meanwhile, as on the desktop.
  - It starts straight in front of you: 1 m away, a little below your eyes, at most 1.4 m wide and
    0.8 m high. It does not follow your head.
  - **The grips move and resize the screen just as they do the workspace**: one grip moves and turns it,
    both together make it bigger or smaller (pull apart: larger, so small buttons are easier to hit).
    It grows in its place, 1 m away stays 1 m away; near its normal size it snaps to it with a short
    buzz; **Smoothing** gives it the same weight. It can be 21 cm to 8.4 m wide and at most 6 m away.
    The design's own place and size are not touched: they are as you left them when it is back.
  - Its size is **remembered**, also for the next time you start Fission 180 (one size for all pages).
    Going from one page to another leaves the screen where you put it; after a design it comes in
    front of you again. **≡ > Reset to true size** brings it in front at its normal size.
  - The laser is the mouse on it: trigger to click and drag, two pulls for a double-click, **A** for the
    right-click menu, the left trigger held for Shift, **B** tapped for Esc. The **right thumbstick**
    zooms a drawing, a schematic or a board about the laser's spot (and scrolls Home); the **left
    thumbstick** moves the page inside the screen (while neither **Y**'s palette nor ≡ is open).
  - Pins, traces and a drawing's edges are caught from 0.6 degrees away, about 1 cm on a screen 1 m from
    you. The text stays sharp on a large screen: its picture is drawn up to twice as fine.
- **Home**: while the Home tab is in front (≡ > Home, its tab in the ≡ menu, after closing the
  last design, or VR started on Home) you see the **Home page** on that screen.
  Use it with the laser as with the mouse: **New design**,
  **Open...**, the search box; **two quick trigger pulls on a design's tile** open it (a
  double-click, as on the desktop: the two pulls count when they are within the double-click
  time and about 1.5 cm of each other on the screen; the second one counts where the first
  one was); **A** on a tile opens its menu (Open, Pin, Show in Folder...) on the screen. The
  right thumbstick scrolls it. Once a design is opened or made, the screen goes and the design
  shows. The search box brings the keyboard (Typing words, below).
- **Start a sketch**: on a design (a new one from Home's New design too), **Y > Create Sketch**,
  then point the laser at one of the three plane squares and pull the trigger. **Open an
  existing sketch**: **X**, then two quick trigger pulls on the sketch's row in the browser
  (as a double-click on the desktop), or A on it for its menu.
- **Right thumbstick** up / down: zoom about where the laser points (on a panel: scroll it).

**The laser is the mouse (right controller)**

- Point at the design: faces light up as under the mouse. **Trigger** = left mouse button: click
  to select, click to place sketch points, hold and drag (Extrude's arrow, the Move tool's
  arrows, sketch geometry). **A** = right mouse button (the right-click menu, also on the panels).
  Pulling the trigger jerks the controller a little: a click stays a click when
  the laser turns up to 2 degrees in its first 0.4 seconds (one click picks a face, also in
  Extrude); a drag starts once it turns or moves further, or after that.
- In the **View workspace** the laser only looks: nothing lights up and the trigger selects
  nothing, whether you click or drag (the grips still move and zoom the world).
- **B has two jobs.** **Tap B** (press and let go quickly) = the **Esc** key: it ends a constraint
  tool that waits for more picks, cancels a half-drawn line, a half-placed shape or the open
  command, closes a dimension's value box, the right-click menu or Select Other, and in a field
  you are typing into it does what Esc does there (a dialog's Cancel). With an **X, Y or ≡ panel
  open, a tap of B backs out of it** as the left trigger does (a fanned-out group folds back, the
  pin menu or a page of the ≡ menu closes first, else the panel closes) and does nothing else:
  the tool running and the selection stay, as Esc with a menu open on the desktop only closes
  the menu. **Hold B while you click** with the trigger (or A) = **Shift**-click: the click
  **adds** to the selection (on the design and on the panels), as Shift-click does on the PC;
  letting B go after such a click sends no Esc. (In the View workspace a tap of B does nothing on
  the PC: Esc there would end VR.)
- **Shift with the left hand too**: hold the **left trigger** (with no X, Y or ≡ panel open)
  while you click with the right trigger: the clicks add to the selection (three edges, then
  Fillet; two sketch lines, then Equal). The status display on the right controller shows **+**
  in front of the scale meanwhile. With a panel open the left trigger still backs out of it.
- **Double-click**: two quick trigger clicks at the same spot (within the system's double-click
  time, about 0.4 s; your hand may turn up to 1 degree between them) are a double-click, in the
  3D view as on the panels, as with the mouse: change a sketch dimension, select a curve's whole
  chain, end a line chain, edit a sketch text.
- The laser has **weight** too: while your hand is nearly still it is heavy, so your hand's
  small shake does not make it (or a sketch point it places) twitch; when you swing the
  controller quickly it gets light and follows at once, so big moves do not lag (**Smoothing**
  sets how heavy, for the workspace too). In a sketch, a point that snapped to an end, a middle,
  a centre or a grid line stays snapped while your hand rests near it, until you clearly move
  away; a laser swept across a snap does not stick to it. What it lights up and what the trigger picks is always the laser as you see it. Whether
  a press is a click or a drag goes by your hand, not by the laser: press as soon as your hand
  stops, while the laser is still catching up, and it is a click (the 2 degrees above are your
  hand's).
- These work as with the mouse on the desktop, whatever the desktop window shows: lines
  drawn with trigger clicks join end to end (press and drag on the last end for a tangent arc,
  double-click it to end the chain);
  hold the trigger still on the design for about a second for **Select Other**; hold it on empty
  space and sweep for a selection box (drawn in the headset too: blue for a window, dashed green
  for a crossing box, as on the desktop, on the plane through the laser's dot). A tool's arrows (Extrude, Move, Revolve's disc) and
  Create Sketch's plane squares are drawn in front of the design, as on the desktop, at a size
  of their own in the headset (a desktop pixel of a handle is 0.08 degrees: Extrude's arrow is
  about 2 cm long at arm's length, whatever the zoom); they light up under the laser and are
  grabbed exactly where they are drawn.
- A sketch's **dimensions show their values**, at a size of their own in the headset (a
  desktop pixel of the text is 0.08 degrees, like the handles: a value about 1 cm high at
  arm's length, whatever the zoom), the right way round from either side of the sketch. Point
  the laser at a value to light the dimension up; click it as with the mouse, double-click it to
  open its value box (a tap of B closes it again).
- While you hold the trigger or A in the 3D scene, the real mouse is ignored there: a hand
  resting on the mouse cannot interrupt a drag in VR.
- Moving a single part: the **Move tool** (from the Y palette), then drag its arrows.

**The palette (left controller)**: one panel at a time; the **left trigger** backs out: with a
group of the Y palette fanned out it folds the group back first, the next pull closes the panel.
With no panel open, the left trigger held is Shift (above).

- **Y**: the toolbar as half circles around the controller (every tab the same size): the active
  tab's pinned tools, the groups (CREATE, MODIFY ...) around them. Pick with the laser and
  trigger, or tilt the **left thumbstick** like a weapon wheel (the tool lights up and a small
  arrow on the ring shows where the stick points) and click it in. Only the laser opens a
  group's full list (it fans out); in an open list the stick picks its tools. A drifting stick
  does nothing: the stick has to be tilted about halfway.
  **Pin and unpin tools**: point the laser at a tool (on the inner arc, or in a group's open
  list) and press **A**: a small menu opens there with **Pin to Toolbar** or **Unpin from
  Toolbar**, as the desktop's right-click menu offers; pick it with the trigger. The palette's
  inner arc and the desktop's toolbar change at once (the open list stays open). A again, the
  left trigger, a trigger or stick click beside the menu, or pointing the laser away closes it.
- **X**: the browser and the timeline beside the controller (click them with the laser; two
  quick trigger pulls are a double-click: on a sketch, it opens the sketch). The timeline shows its
  row of steps only, however tall the desktop's bar is. In the **ANIMATION** workspace the
  **animation's timeline** is there in its place (below).
- **≡, a short press** (holding it stays Virtual Desktop's own menu): a wide, low menu with a row for
  each kind of thing (about 42 cm wide and 25 cm tall; it was one column 59 cm tall): documents side by side (switch, close,
  Home: closing a design with changes first saves its automatic version, then VR shows what is
  in front now), Home / File / New / Open / Save / Undo / Redo (**File** shows the desktop's File menu:
  Save As, Export, Insert ...; Back or the left trigger return), the workspaces, the toolbar
  tabs (they change what Y shows), **Display & grid** (VR's **draw styles**: **As is**, **Shaded**, **Wireframe** ...; and the desktop's bar
  at the bottom of the 3D view, which the headset does not show, from the same list: Orbit,
  Zoom, **Grid and Snaps** with **Snap to Grid**, **Incremental Move**, **Set Increments** and
  **Grid Settings**, Viewports, and **Display Settings**: **Visual Style** (Shaded with Hidden
  Edges ...), **Environment**, **Effects** (Ground Shadow ...), **Object Visibility** (show or
  hide all sketches, construction planes, origins ...), **Camera**. Each runs what the bar runs,
  greyed and ticked (☑) as there, and the page stays open, so you see the tick change; Set
  Increments and Grid Settings open the desktop's dialog on the left of the controller. Display
  Settings and its lists open as pages of their own; Back or the left trigger go one page up.
  Orbit, Look At, Pan, Zoom, Fit and Viewports move the desktop's camera only: VR's world stays
  where you put it), the **AI panel** (below), **Reset to true size**,
  **Hologram**, **Close VR** (on the Quest: **Quit Fission 180**), **Messages** (what VR's message
  line said, below), and **VR settings**: the colour Virtual
  Desktop keys out as **R, G, B** sliders 0-255 (drag with the laser and trigger; the left
  stick left / right moves the slider you pointed at by 1; set the same numbers in Virtual
  Desktop), presets (green, blue, magenta, black), **Keying** (off by default: a plain dark void;
  while it is on, VR's own colours keep clear of the key), a warning when the look uses a colour
  near the key; the skybox; **Smoothing**: the weight of the workspace and the laser, **Strong**
  (the default: the workspace trails a quick move by about a seventh of a second; the laser is
  heavy while your hand is still and light when it moves fast), **Normal** (half that) or **Off** (no lag at all; the controllers are never smoothed). A
  level chosen in 0.1.0-beta.4.3.2.vr.2.2 (when Smoothing smoothed the controllers) is not kept:
  Strong until you choose again. Back or the left trigger return.
- **Passthrough** (Fission running on the Quest itself, the APK): your **real room around the
  design**, through the headset's cameras. It is on by default; switch it with **≡ > Passthrough**
  or in **VR settings** (**YOUR ROOM > Passthrough: see your room**, above the green screen). While it is on, the skybox and the floor grid are not drawn (your real
  room and floor are there); the design, the panels, the controllers, the laser and the keyboard
  are drawn as always. Passthrough and **Keying** exclude each other: turning one on turns the
  other off. It is remembered for next time. It is offered only where the headset can do it: on the
  PC through Virtual Desktop it is not (use Virtual Desktop's own passthrough with the green
  screen); if the headset stops showing the room, VR's message line says "Passthrough stopped ..."
  and the void is dark again. Test steps for the headset: `quest-native/work-test.md` (Quest 3).
- **AI panel**: ≡ > **AI panel** (or UTILITIES > AI from Y) opens the desktop's
  AI panel, and VR shows it on the **left side of your left controller**, where the dialogs go
  (beyond any dialog open now): its title bar with the X, AI control, Your AIs, and the **Chat**
  and **Activity** tabs, live, so you see the AI working (a new Activity line or chat message
  shows within a second). Click it with the laser and trigger, scroll a list with the right
  stick. Click the chat's message box (or the key or address box) and the keyboard comes to type
  it (Typing words, below). Its **X**, the same ≡ button or
  UTILITIES > AI again close it, in VR and on the desktop. An AI call while it is closed opens it
  on Activity, as on the desktop.
- The palette and the menus stay put on the left controller: they turn with it, never towards
  your head.

**What Fission says**

- **Why something did not happen**: what the desktop says next to the mouse (a tool that cannot
  start, "Select a sketch (or a flat face) first ...") shows as a short line on the **right
  controller**, under its scale display (it moves with your hand; the laser goes through it), in
  orange with a short buzz; so does a step of the design that fails in a recompute and a warning
  of Fission's. A sketch tool's prompt ("2-Point Circle: click ...") is the line's text while the
  tool runs, its refusals in orange; with nothing else to say, the selection's area or length.
  A message stays a few seconds (longer for a longer one), then fades. **≡ > Messages** lists the
  last 100, newest first (the right stick scrolls; Back or the left trigger go back). Hover
  tooltips of the desk's own mouse are not shown in VR on a PC.
- **"Working…"**: while Fission saves or computes, the headset's picture stands still (VR draws on
  the thread that computes). Just before a save ("Saving a version of Turntable…", also the
  automatic version when a design closes), Compute All, or a preview of a design whose last one
  was slow (Extrude on a detailed body: "Working on Turntable…"), VR shows one frame with the note
  in front of your eyes, so the still picture says why. The note goes once the work is done.

**Dialogs and numbers**

- A tool's dialog, a message, a menu or a list that opens while VR runs sits on the **left side
  of your left controller**, tilted for reading and fixed to the controller (it moves with your
  hand, never with your head); several sit side by side, the newest nearest the controller; a
  tall dialog is shown smaller. A drop-down list stays on its dialog. Click them with the laser.
  Windows that need a typed name say "Type the name on the keyboard". A trigger press on the
  design while a menu is open (the right-click menu, a list) only closes the menu, as a mouse
  click beside a menu does.
- A **number pad** shows up for any value box (Extrude's distance, a line's length, a
  rectangle's sides, **Sketch Dimension**'s value and a sketch fillet's radius, a **Change
  Parameters** expression ...) on your left controller, between the controller and the tool
  ring: type with the laser; **+ − × ÷ ( )** are always there, **−** first types a negative number
  (Extrude into the body), **unit** cycles mm / cm / m / in / ft, **Next** goes to the next value
  (Tab: a rectangle's second side), **Enter** applies. The value boxes the desktop shows beside
  the shape (a sketch tool's, Extrude's next to its arrow, Sketch Dimension's) are not drawn in
  the headset: their value is the line at the top of the number pad. The pad also has **= abc**
  (left of Enter): it starts a formula ("=") and brings the keyboard below, for a parameter's
  name or a formula such as `=width/2`; click the field again for the pad.
- **Typing words**: a box that takes text (renaming in the browser, a parameter's name, the S
  search, Home's search, SKETCH > Text, a dialog's name box, the AI chat) brings the **keyboard**,
  below your left controller and the number pad (keys of 2 cm): **⇧** makes the next letter a
  capital (twice: capitals stay on), **?123** / **abc** switch between letters and signs (the
  digits are on both), **space**, **⌫**, **← →** move the caret, **Enter** takes the text (in
  SKETCH > Text's box: a new line), **Next** is Tab, **Hide** puts it away until you click the
  field again, **Esc** is the Esc key. A password box (the AI chat's API key) shows its dots, as
  on the desktop, never the key. The number pad never shows for words, the keyboard never for a
  value (one way to type each).

**Animation**

**≡ > Animation** switches the design to the ANIMATION workspace; **Y** then has its tools (Transform Components, Auto
Explode, Show/Hide, Create Callout ...) and **X** the **ANIMATION TIMELINE** in the design timeline's place, 40 cm wide (until
2026-12-31 it was in the desktop window only, so there was no Play in the headset). With the laser and the trigger:

- **Play / Pause**, to the start or the end, one action back or on, loop, the speed. While it plays, the parts move with every
  picture of the headset, in a design that is not too big for that; else as often as leaves your head's movement smooth.
- drag the **playhead** along the ruler, or click where it should go: the parts follow;
- click a **bar**, drag it, drag its ends (the last 7 mm of it), two quick trigger pulls or **A** >
  **Edit Start/End** to type its times on the number pad;
- the **storyboards** are tabs under it: click one, **+** makes a new one, two quick trigger pulls rename it on VR's keyboard,
  A on a tab copies, reverses or deletes it. The right stick scrolls when there are more than six rows.

Your head is the view, so nothing of it is recorded in the headset: View actions are made in Fission's window on a PC, and
View says so (the Quest does not offer it). Those a storyboard has already do nothing in the headset. **Publish Video** is on
the PC too. ≡ > **Undo** takes back one step, and leaving the workspace puts every part back where the design has it.

**Stop**: ≡ > Close VR, the VR command or View's VR button again, Esc in the View workspace, or
ending the app from Virtual Desktop's menu. Closing Fission 180 while VR runs stops VR first.

Fission 180's report view (View > Panels > Report view) has lines starting
`[Fission 180] VR:` that say what was found (the runtime, the picture size, the controllers,
hand tracking) and, now and then, the frames per second and the scale.

## What to tell Claude

- Did it start? If not, the message and the report view lines (especially the first VR line:
  "controller bindings refused" would mean the Quest controllers were not accepted).
- Do the laser and the trigger hit where you point? Do sketching and dragging arrows work?
- Do X, Y and a short ≡ press open their panels? Are the panels readable and well placed?
- Is the AI panel readable where it is (left of the left controller)? Would you rather have it
  bigger, or placed in the room in front of you?
- Is it smooth, or does it stutter (the frames per second line)?

## Known limits of this version

- **No OpenXR see-through with Virtual Desktop**: use its green screen on the void colour.
- Passthrough (the Quest's APK): **see-through things let a little more of the room through than
  they should** (a panel's backing, Hologram bodies, Neon's glow), and where one lies over the
  design a faint trace of the room can show through the design behind it (about 15 % behind a
  backing 82 % opaque). Coin blends the pictures' transparency (alpha) with the same rule as their
  colours, so a see-through thing over nothing leaves alpha a x a instead of a (0.72 for a 0.85
  backing) and over something solid 1 - a + a x a instead of 1. Solid things are exact. A
  separate rule for alpha (glBlendFuncSeparate) would fix it; it needs a change in Coin or gl4es
  (not done).
- Undo while drawing lines: the Line tool goes on from the last line's end only when the
  desktop window shows that end; otherwise click where the next line starts.
- ≡ > Display & grid's draw styles (**As is**, **Shaded**, **Wireframe** ...) and the same page's
  **Display Settings > Visual Style** both set how the 3D view is drawn: the last one you pick wins, but each
  keeps its own tick, so they can disagree (VR's are FreeCAD's draw styles; Visual Style is
  Fission's, the desktop bar's, with hidden edges).
- A drop-down list opened on the AI panel (the chat's AI choice) sits with the dialogs beside
  the controller, not on the AI panel.
- Shift (B held, or the left trigger) does not select a range of rows in a list such as the X
  panel's browser: a pull there selects that one row.
- The message line shows the prompts of Fission's own sketch tools (circles, rectangles, arcs,
  slots, fillet, offset ...); the Line tool is FreeCAD's own under the hood and its words are not
  shown. The working note comes before Fission's saves, Compute All and the feature dialogs'
  previews (after one that took half a second or more): FreeCAD's own long commands (Insert STEP,
  a recompute started by FreeCAD itself) still freeze the picture without a word, and the picture
  still stands still while Fission works (the note explains it, it does not keep VR moving).
- **The 3D window keeps working**, but Fission's window can feel less smooth while VR runs (the
  VR pictures are drawn on the same thread).
- Linux: works with a GLX desktop (`QT_XCB_GL_INTEGRATION=xcb_glx`); Wayland is not supported.
- The drag arrows and plane squares are drawn in VR by switching on FreeCAD's own "on-top" pass
  while VR draws (its flag is found in FreeCAD's library by name). A FreeCAD build where it cannot
  be found draws them not at all, as before, and says so once in the report view
  (`VR scene: drag arrows and plane squares cannot be drawn in VR in this build`). The Windows
  name (`?render@So3DAnnotation@Gui@@2_NA`) is exported by the shipped FreeCADGui.dll (checked).
- The thumb rest has no glow of its own (on the real controller it is a plain part of the face).
- Handles whose own code measures the mouse in pixels without Fission's handle helpers (some
  sketch handles) take the laser at the pointer camera's size, a little wider than drawn.
- A sketch's **constraint icons** (horizontal, vertical, parallel ...) are drawn beside their
  lines as on the desktop, but pixel for pixel in the headset's own pixels (Coin draws a
  picture that way): about half the size the handles and the dimension values are drawn at.
- FreeCAD keeps one text size per dimension, from the last picture drawn (VR's or the
  desktop's): while VR runs, the desktop's mouse finds a dimension's value at the size VR drew
  it, and the laser, just after the desktop window redrew, at the desktop's size. Hold the laser
  still on a value to click it.
- A very short, quick drag (under 2 degrees, 6 mm of hand movement and 0.4 seconds) counts as
  a click: hold the trigger a moment, or move further, to drag.
- See-through shapes are sorted triangle by triangle in each eye's picture, as the desktop does
  when it redraws: a design with many large see-through bodies costs VR more time per frame.

## How it is built (for the next developer)

The VR port (`docs/superpowers/plans/2026-12-11-vr-port.md`): the C++ module is thin, Python
builds the scene and does everything else, so most fixes ship as quick updates.

- `src/Mod/Fission180XR/` (C++, the Python module `Fission180XR`): the OpenXR session; every
  input read once per frame (head, both controllers' buttons, sticks, grip and aim poses, tracked
  hands' joints); drawing the Coin scene Python builds (the "room") once per eye under its own
  camera; the background colour; the controllers' buzz. `xr_view.cpp` (session, input, drawing),
  `xr_math.h` (vector maths, unit tested), `module.cpp` (`probe`, `start`, `wait`, `render`,
  `set_background`, `haptic`, `info`, `stop`, `status`, `snapshot`: contract C1 in the plan).
- `src/3rdParty/OpenXR-SDK/`: Khronos' OpenXR loader (Apache-2.0), built static.
- `src/Mod/Fission180/fission180/vr_view.py`: the VR app: VR's own OpenGL context (shared with
  the 3D views), the frame timer (wait, the room, the left hand's panel buttons, the layers
  `vr_menus`, `vr_panels`, `vr_ai`, `vr_keypad`, `vr_keyboard`, `vr_pointer`, `vr_messages`,
  `vr_feedback`, `vr_buttons` in that order, render), the `show_now(prepare)` frame shown at once
  outside the timer (a frame inside the frame when asked during one, as a modal dialog's event
  loop runs them), the `Context` every layer gets. A layer that raises is switched off with one
  line in the report view. `ctx.shift`: the left trigger held as Shift (`vr_app_core.shift_held`,
  worked out before the panel buttons, so the pull that backs out of a panel is never Shift),
  handed to `pointer.set_vr_shift` each frame. Fission 180 closing (`mainWindowClosed`,
  `aboutToQuit`) stops VR first and VR does not start again (`_hook_quit`, `_QUIT["closing"]`).
- `vr_ai.py` (the rules in `vr_ai_core.py`): the AI panel in VR: while the desktop's AI dock shows
  (`ai_panel_ui`), a `vr_panels.MirrorPanel` of it on the left controller, beyond the dialogs
  (`vr_panels_core.left_stack`); a new picture only when the dock repainted (the panels layer's
  capture throttling; a minimized window every `POLL_S`). Its text boxes (the chat's message box,
  the key and address boxes) get VR's keyboard (`vr_keyboard.text_field`) and no note; the note
  "Type it on the keyboard" is left for a text box neither the keyboard nor the pad serves. The
  ≡ menu's AI button (`vr_menus_core.Menu(ai=...)`) runs `ai_panel_ui.toggle`, as UTILITIES > AI
  does.
- `vr_keypad.py` (`vr_keypad_core.py`): the number pad, for value fields (`value_field`: spin
  boxes, Fission's value boxes, Sketch Dimension's box, number-only fields, formula boxes such as
  Change Parameters' cells, `PAGE_PROPERTY` "123"); with VR's keyboard among the layers its
  "= abc" key (`FORMULA`) hands the field to it. `vr_keyboard.py` (`vr_keyboard_core.py`): VR's
  text keyboard, for every other text field and text box (not FreeCAD's own editors); the same on
  the PC and the Quest (the round 4's ABC page on the pad was merged into it, 2026-12-15).
- `vr_buttons.py`: B. A tap (`vr_input.Tap`) is Esc, delivered as the keyboard's would be
  (`vr_app_core.escape_route`: an open pop-up, the field VR types into, a modal dialog, else the
  3D view; ShortcutOverride first, then the window's Esc shortcut such as
  `preview.EscapeCancels`, else the key itself, also when Fission is not the desktop's active
  window); nothing in the View workspace on a PC. With a left-hand panel open (`ctx.open_panel`)
  and no Qt pop-up over it, a tap steps back out of the panel as the left trigger does
  (`vr_app_core.b_press` / `step_back`, `OpenPanel.back`) and sends no Esc. B held while clicking
  is Shift (`vr_input.shift`: `vr_pointer` and `vr_panels` add it to their events).
- `vr_room.py`: the scene (head light, skybox, floor grid, the world with the 3D view's own scene
  graph, ruler, the scale on the right controller, controllers, laser, finger tips);
  `vr_skybox.py`: the skyboxes (pictures: `docs/fission180/vr-feedback/skybox-*.png`, made by
  `tools/fission180/vr_skybox_pictures.py`); `vr_math.py`, `vr_input.py`, `vr_app_core.py`,
  `vr_room_core.py`, `vr_settings_core.py`, `vr_skybox_core.py`: the pure parts, unit tested;
  `vr_settings.py`: the green-screen colour and keying, passthrough, the skybox, the smoothing and
  the resolution scale in FreeCAD's parameters; `vr_look.py`: VR's colours in the look, kept clear
  of the green-screen colour. Smoothing is weight on what follows the hands, never on the
  controllers' poses (`vr_input` gives the headset's own, moved by `vr_input.FIT`: the runtime's
  own fix plus the VR page's Controller position, `vr_settings_core.controller_fit_m`): the world follows the grab
  (`vr_math.WorldGrab`, `follow_world`: about the hands, settling exactly on the target) and the
  laser's direction follows the aim (`vr_math.SteadyDirection`, the One Euro filter: its weight
  falls as the hand turns faster, in `vr_view.Laser`: the laser
  as drawn is the one every layer picks with; click or drag is judged by the hand's own aim,
  `vr_pointer.Pointer.hand_ray`, `vr_pointer_core.press_holds`); a first-order lag by the VR
  frame's time (`vr_math.follow_part`), the weights per level (the laser's at rest) in
  `vr_settings_core.SMOOTHING_WEIGHTS`. Since 2026-12-22 also: the
  ray starts from the hand's place without its tremor (`vr_math.SteadyPoint`, never over 1.5 mm from
  the hand), and it stays where it was while the finger closes the trigger (`vr_math.PullHold`), so a
  click lands where it was seen; both off with Smoothing Off.
- `vr_scene.py` (the maths in `vr_scene_core.py`): what FreeCAD's desktop viewer does for the 3D
  view's scene and VR's eyes do not, done around each picture (`drawing()`, round
  `Fission180XR.render()`) and each VR pointer event (`picking()`), put back afterwards without
  telling Coin: FreeCAD's on-top pass (So3DAnnotation: drag arrows, plane squares; Fission's
  `handle_look.top_root` nodes put them in front of the design), and FreeCAD's SoShapeScale
  handles drawn at VR's own handle size (it works a pixel out in the room's metres, 1000 times too
  small in the design's millimetres). Fission's handle maths gets the same size through
  `pointer.pixel_mm` (`handle_look.mm_per_px`, `handle_look.reach_px`). The world is drawn with
  the depth test FreeCAD's 3D view uses (GL_LESS: with VR's GL_LEQUAL a face covered its own
  preselection colour, drawn first at the same depth) and sorts see-through shapes as it does
  (triangle by triangle: sorted object by object, a finished sketch's areas and Extrude's picked
  profile covered the sketch's lines, which showed as a few dots). FreeCAD's dimension labels
  (SoDatumLabel) size their text from the camera's focal distance (the eye cameras keep Coin's
  5 m: the text came out 0.005 mm a pixel, a speck): while VR draws, an SoCallback in VR's world
  (only while the scene shows dimensions) gives them `vr_scene_core.label_focal`, a label pixel
  being a handle pixel at the labels' middle, and each label its sketch normal in the room (it
  picks which way round to draw the text from that and the camera's direction). The sketch's
  constraint icons are moved off their lines by Sketcher's SoZoomTranslation, whose unit comes
  from the camera too (they sat on their lines): while VR draws, each move is made at
  `vr_scene_core.icon_unit_mm` for the icons' middle.
- `vr_pointer.py` (the maths in `vr_pointer_core.py`) and `pointer.py`: the laser is the 3D
  view's mouse. Each Qt mouse event is sent with the view's camera swapped for a pointer camera
  looking down the laser; `pointer.global_pos()`, `buttons()` and `spot()` answer for that event.
  Code that acts on an event later, from a timer (Select Other's long press, the selection box,
  the Line tool's chain, Extrude's snap), keeps `spot()` or `seen()` and works inside
  `looking_as()` or `as_seen()`; Coin draggers' polls (hover, grab size) look at `recent(view)`.
  While a VR button is held, `RealMouseGuard` keeps the real mouse's events out of the 3D view.
- `vr_menus.py` (the layout in `vr_menus_core.py`): the Y palette and the ≡ menu. The ≡ menu's
  File page is `ribbon_config.FILE_MENU`, its navigation bar page (`ViewMenu`) is
  `ribbon_config.NAV_BAR`, the lists the desktop builds its File menu and its navigation bar
  from, run through `ribbon_ui.resolve` / `ribbon_ui.run` and greyed and ticked by the same rules
  (`ribbon_ui.is_active`, `is_checked`), so VR never drifts from the desktop.
- `vr_panels.py` (`vr_panels_core.py`), `vr_windows.py`: the panels (contract C5), the X panel,
  every pop-up and dialog on the left controller. `vr_home.py` (`vr_home_core.py`): the flat
  page in front (`page_in_front`: Home, a drawing, a schematic, a board...) as one screen in the
  room (`vr_view.active_view` is None then: the world is empty; `_follow_view` looks at once when a
  page comes or goes). While it shows, `ctx.screen` is set and `vr_room` gives the grips to it:
  `vr_home_core.ScreenGrab` is `vr_math.WorldGrab` (the thresholds, the snap to 1:1, the weight)
  with its own rule for size (about the screen's own spot in front of the hands, not about the hands:
  a screen pushed away as it grows would look hardly larger) and its limits. `ScreenPlace` says where the
  screen is (in front when new, where it was from page to page, the size kept in `vr_settings`).
  `Screen._suit` fits the picture and the pick reach to the size and distance
  (`picture_ratio`: 1, 1.5 or 2 page pixels to a pixel, `eye` 20 pixels a degree, at most 5.6
  million pixels; `laser_reach_px`: 0.6 degrees, 6 to 16 pixels). The picture is cut in pieces of
  384 pixels (`PIECE_PX`) and only those that changed go to the graphics chip (`MirrorPanel._upload`;
  the log says what the pictures took when the screen goes: `Screen._say_costs`);
  while a stick zooms or moves the page, and 0.3 s after, it is drawn 1 to 1 (`MOVING_S`). The
  design shown when the page came is kept with its world (`vr_home_core.BeforeHome`,
  `vr_room.Room.keep`); the same design (document and 3D view) back after it gets it back
  (`Room.put_back`), any other is placed afresh (`ctx.reset_world`). A mirror
  panel's double-click is timed by the VR frame's clock and forgives the jerk of a trigger pull
  (`vr_panels_core.DOUBLE_SLOP_M`, the second press on the first one's spot). Its mouse events
  carry `pointer.modifiers()` and B's Shift, as the 3D view's do. Qt's own Shift range in a list or tree also
  reads the app's keyboard state (`QAbstractItemView::currentChanged` resets the range's start
  from `QGuiApplication::keyboardModifiers()`), which only real input sets: no range there.
- `vr_messages.py` (`vr_messages_core.py`): VR's one message line, on the right controller, and
  the ≡ menu's Messages page: `commands.tell` wrapped while VR runs, the running sketch tool's
  `Hint` (its prompt steady, its refusals as messages), failed steps after a recompute, Fission's
  WARNING report lines, the selection read-out; Qt's tooltips on the Quest only
  (`SCAN_TOOLTIPS`). Refusals in `vr_look`'s `refusal` colour. (The round 4 built a second line
  under the laser's dot in `vr_feedback`; merged into this one, 2026-12-15.)
- `vr_feedback.py` (the rules and maths in `vr_feedback_core.py`): the working note and the
  selection box (the VR gap audit's items 9, 10). `with busy(text, slow_key=None)` round a
  blocking call shows the working note through `vr_view.show_now` (wait() and render() only: no
  input read, no layer run) and hides it after; `slow_key` (a design's name) only when that
  design's last call under it took 0.5 s or more (`Slow`). Hooks: `versions_ui._freecad_save`
  (every Fission save, the automatic version on close too), `compute_ui.compute_all`,
  `preview.recompute` (with `slow_key`: every feature dialog's preview and OK). The selection box:
  while the pointer layer holds the left button and `selection_ui`'s `RubberBand` has points,
  each of its pixels' rays of the pointer camera (`vr_pointer_core.Camera.ray`) crosses the plane
  through the laser's dot square to the laser (`on_plane`), in the design's mm, drawn in the
  room. Colours: `vr_look`'s `accent`, `box_window`, `box_crossing`.
- Double-clicks in the 3D view (`vr_pointer_core.DoubleClick`, `vr_pointer.Pointer._double`): a
  second press of the same button within Qt's double-click time and `DOUBLE_PX` of the first (as
  the first press's camera sees the drawn laser), or with the hand's aim turned less than
  `DOUBLE_CLICK_DEG` (`hand_still`), goes as `MouseButtonDblClick`, timed by the VR frame's clock.
  The events carry `pointer.modifiers()` (the keyboard's, plus Shift while `pointer.vr_shift()`)
  and Shift while B is held.
- The command `Fission180_VR` (`commands.py`, UTILITIES > UTILITY); `view_ui.py`: View's VR button.
- Tests: the unit tests (`Fission180Tests/unit/test_vr_*.py`); the GUI scenario `vr_app` (the
  whole app with a pretend headset, `Fission180Tests/gui/fake_xr.py`, and pretend controllers,
  `vr_drive.py`; the steps are in `vr_app_steps.py`); `tools/fission180/xr_check.sh` (the C++,
  the module built against the FreeCAD AppImage's Coin, and real FreeCAD with Monado's simulated
  headset: 3a the module's own API with Monado's simulated controllers
  (`Fission180Tests/gui/xr_api_gui.py`), 3b `Fission180Tests/gui/vr_gui.py` runs the same steps
  as `vr_app` with the real module and looks at the pictures).
