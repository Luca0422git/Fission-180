# The full VR port: design (branch `experimental-vr`)

Status: **draft, written for Luca's review** (2026-12-11). Follows the VR view
(`2026-12-10-vr-view-design.md`), whose first version Luca tested in his Quest 3 on 2026-12-11:
true size exactly 1:1 against a printed part, pinch / grip / two-hand scaling "feels great",
smooth. Luca's drafts and his words: `docs/fission180/vr-ui-drafts/` (README.md quotes him).

## 1. Intent

Luca wants to **design in VR**, not only look: sketch, extrude, move parts, with the same tools as
Fission on the desktop, in his Quest 3 (Windows PC, Virtual Desktop, VDXR). The VR view showed
that true size and handling work; this turns it into the full OpenXR port he asked to keep the
path open for. Fission on the desktop stays the main program: VR is another way to drive the same
open design, not a second app.

## 2. What Luca decided (his words in the drafts README)

- **The left controller is a paint palette.** Everything is hidden until a button opens it; the
  menus are attached to the drawn left controller and move with it.
  - **X**: the **browser and the timeline** as one L-shaped panel beside the controller.
  - **Y**: the **toolbar**: a half circle of the toolbar's pinned tools around the controller,
    with a ring of the groups (CREATE, MODIFY, ...); a group fans out a bigger half circle with
    all its tools ("like a paint pallet").
  - **≡ (menu)**, short press: the top bar: document tabs, quick access (home, file, new, open,
    save, undo, redo), the workspace switch (DESIGN ...) and the toolbar tabs (SOLID, SURFACE,
    MESH, SHEET METAL, PLASTIC, UTILITIES); a tab changes what the Y palette holds. A long hold
    stays Virtual Desktop's own menu (Luca: it only acts when held).
  - Picking in a palette: the **right controller's pointer + trigger**, or the **left
    thumbstick as a weapon-selection wheel**; a push towards a group (or a pointer click on it)
    fans its tools out.
- **The right controller's pointer is the mouse.** Its trigger is the **left mouse button**
  (Luca, asked because his first answer said "right click": "Yes, the right trigger should be the
  LEFT click of the mouse"):
  hover highlights, click selects faces and places points, hold-and-drag draws sketches, drags
  Extrude's arrow and the Move tool's arrows, "exactly like fission on desktop". How it is built:
  "however you implement it is fine with me. Just make it work."
- **Grips move the whole workspace** (not only the model): one grip pulls you around, both grips
  pulled apart / together zoom; work planes, sketches, grid and model move together, so you can
  fly up to a detail and work there.
- **Moving a part on its own only with the Move tool**, with the same arrows as on the desktop,
  dragged with the trigger. (This replaces the VR view design's "grab a single component".)
- **Numbers**: where the desktop shows its floating value box (next to Extrude's arrow, while a
  sketch line is drawn), a **calculator-like number pad with big buttons** pops up.
- **Reset to true size** moves into a menu (A / X are taken).
- From the first test (noted 2026-12-11): **R1** choose the void colour (Virtual Desktop keys out
  a colour; black today); **R2** close VR from inside VR; **R3** the controllers drawn where they
  are; **R4** View's viewing options in VR (Hologram, wireframe, ...). The yellow outlines in his
  photos are his Neon Lights "Johnny" theme: VR shows the theme as it is.

## 3. Goals, non-goals, anti-goals

Goals:
- G1. Every tool of the desktop ribbon can be started in VR, and used with the pointer and the
  number pad as on the desktop: no tool is rewritten for VR.
- G2. What VR shows is always the desktop's state (same design, same selection, same dialogs,
  same undo). Doing something on the desktop while VR runs shows in VR at once, and the reverse.
- G3. True size stays the default and obvious (the scale label; reset in the ≡ menu).
- G4. Each step can be tried in the headset on its own, through the VR update line.
- G5. Never crash or freeze Fission, never lose work: VR ends cleanly, the design keeps every
  change made in VR (undo works for them like any other).

Non-goals (for now): VR without controllers (hand tracking stays the view-only handling of the
VR view: pinch to grab and scale); typing text (names, notes) in VR; several people in one
session; a standalone Quest app; macOS.

Anti-goals:
- A VR copy of Fission's UI that drifts from the desktop (a new tool on the desktop that is
  missing in VR, a dialog that behaves differently).
- A pointer that clicks somewhere other than where the laser visibly hits.
- A wrong size presented as true size (as before).
- VR that freezes the desktop or leaves the 3D view broken afterwards (as before).

## 4. Approaches (how it is built)

Luca handed the "how" over ("Just make it work"). Considered:

- **A. Mirror the real Fission (my call, chosen).** The pointer feeds Fission's own 3D view the
  mouse events it expects; the browser, timeline and task dialogs are Fission's real Qt widgets,
  shown in VR as live pictures and clicked through; the palettes are drawn by VR from the same
  ribbon definition the desktop uses (`ribbon_config.py`: each group's `big` list = the pinned
  tools, its `items` = the drop-down). One source for both, so VR cannot drift; every tool works
  the day it works on the desktop. Cost: the pointer-as-mouse trick is unproven (section 6.3), so
  it is tried first.
- B. A VR-native UI (own browser, own dialogs, VR versions of each tool). Most "VR-feeling", but
  hundreds of tools to rebuild and keep in step: it is the drift anti-goal.
- C. Just show Fission's whole window as a flat screen in VR. Virtual Desktop already does this;
  it is not Luca's palette design and gives no true-size 3D work.

## 5. Controls (my calls where Luca did not decide; marked *call*)

| Control | Does |
|---|---|
| Right trigger | Left mouse button (click, hold to drag) at the laser's hit |
| Right **A** | Right mouse button: Fission's right-click (marking) menu, at the laser; in the Y palette: Pin to Toolbar / Unpin from Toolbar (Luca, 2026-12-13: "I propose the A button to be the right click"; it was B until then) |
| Right thumbstick up / down | Mouse wheel (scrolls a panel under the laser; in the 3D scene it zooms the world like the grips) (*call*) |
| Right **B** | Nothing for now (free since A became the right click, 2026-12-13) |
| Either grip | Grab the world: move / turn it; both grips: zoom it (scale about the point between the hands) |
| Left **X** | Browser + timeline panel open / close |
| Left **Y** | Toolbar palette open / close |
| Left **≡** short press | Top-bar menu open / close (long hold: Virtual Desktop) |
| Left thumbstick | In an open palette: the selection wheel (tilt highlights, click chooses; tilt to the outer edge on a group fans it out) (*call*) |
| Left trigger | Backs out (a "back" / "cancel" for menus) (*call*): a fanned-out group of the Y palette folds back first, the next pull closes the open palette (Luca's drafts) |
| Esc on the keyboard, the desktop VR button | Still end VR |

- Only one left-hand panel is open at a time (*call*: X, Y and ≡ replace each other), so the
  thumbstick always knows which menu it drives.
- The laser shows always from the right controller while VR runs; it ends at what it hits (a
  panel or the design) with a dot. *Call:* it dims while a grip is held (you are moving the world).

## 6. The design

### 6.1 The palette (Y) and the menus

- The arcs are built from the active ribbon tab's groups: inner arc = each group's `big` tools in
  order, outer "extender" ring = the groups (with their titles); a group fans out a larger arc of
  all its `items` (separators become gaps). Icons are the ribbon's own icons, in the theme's
  colours. A disabled tool (the desktop greys it) is greyed in VR too.
- Choosing a tool runs the same command the ribbon button runs, then closes the palette (*call*).
- The ≡ menu: document tabs (switch, close, the Home tab), quick access, the workspace switch and
  the toolbar tabs, as in sketch 3. Plus a **VR** section (*call*, for R1, R2, R4 and reset):
  Reset to true size, View options (Hologram, the display styles incl. wireframe, the same
  switches as View / the desktop), Background (void) colour, Close VR.
- Panels are flat, face the user's head when opened, and keep their place on the controller.

### 6.2 The browser + timeline panel (X) and dialogs

- Fission's real browser and timeline widgets, rendered to a picture (Qt's widget grab) and shown
  as the L-shaped panel of sketch 1; the picture refreshes when the widget repaints. A pointer
  click on the picture is sent to the widget as a mouse event at that spot (so the eye icons,
  expanding, selecting, dragging the timeline marker all work as on the desktop).
- **Task dialogs** (Extrude's panel, sketch dialogs ...) the same way: a panel that appears
  beside the design while a dialog is open (*call*: floating at the right of the work, not on the
  controller, because it holds OK / Cancel the right hand needs).
- The **number pad** (6.4) replaces typing into any value field the pointer clicks.

### 6.3 The pointer is the mouse (the risky part; tried first)

Fission's tools (selection, the sketcher, the arrows) take mouse positions in the 3D view and
make a ray from them with the view's camera. The idea: for each pointer event, the 3D view's
camera is swapped for a **pointer camera** (at the controller, looking down the laser, narrow
field of view), the event is sent at the centre of the view, and the real camera is put back
before anything is drawn. Every tool then gets exactly the laser's ray, without knowing VR
exists. The desktop picture never shows the swap (it happens between two frames).

A throwaway prototype comes first (phase 0) and must show, in the sandbox with Monado's simulated
controllers and then in Luca's headset: hover highlight, click to select a face, a sketch line by
two clicks and by drag, Extrude's arrow dragged, the Move tool's arrows dragged, the marking menu
at the laser. If the trick fails for some tools, those get small adapters; if it fails broadly,
the design comes back to Luca before anything else is built.

### 6.4 The number pad

- Opens where the desktop's floating value box is (next to Extrude's arrow, a sketch line's
  length / angle boxes), facing the user; also when the pointer clicks any value field in a
  panel. Big keys (*call*: 4 x 4, about 3 cm each at true size): 7 8 9 ⌫ / 4 5 6 unit / 1 2 3
  operators / . 0 ( ) =. "unit" cycles mm, cm, m, in, ft; "operators" opens a row + − × ÷.
- It writes into the desktop's own box, so it understands what the box does (`25`, `1 in`,
  `10+5`, parameter names are not typed in VR: non-goal). **=** applies like Enter.

### 6.5 The world, true size and the Move tool

- The grips move the world (design, sketches, work planes, grid together). The scale label shows
  the world's scale ("1:1" / "2.4x"); near 1:1 it snaps (as the VR view does today).
- Grabbing the model alone is gone (*call*, from Luca's "only when the move tool is selected"):
  the Move tool's arrows, dragged with the trigger, move a part.
- Hand tracking without controllers keeps today's behaviour (pinch moves / scales the world), and
  only that: Luca (2026-12-11): "the full control of Fission will need controllers. Thats a non
  negotiable ... hand tracking would only be used to resize and move the workspace". A bare hand
  has no laser and opens no menu; a held controller always wins over hand joints reported for
  the same hand.

### 6.6 VR is its own mode

VR no longer ends when leaving the View workspace (the ≡ menu switches workspaces). It starts
from the View workspace's VR button (*call*: plus a VR button in the Utilities tab, so it can be
started from Design), and ends from the ≡ menu, the desktop button, Esc, or the headset.

### 6.7 Kept from the VR view design

True size first, the floor grid, the scale label, the 10 cm ruler, the frame-time numbers, the
void colour (R1, replaces the dark / chroma switch: one colour setting, black by default), drawn
controllers (R3, simple shapes of our own, never Meta's models) and drawn hand tips for hand
tracking. "Moving single components by grabbing" is replaced by the Move tool (6.5).

## 7. Order of the work (each phase ends with a full build Luca tries)

0. **Prototype: the pointer as mouse** (6.3), throwaway, plus drawn controllers and the laser.
1. **Getting around and the VR menu**: world grab with grips, the ≡ menu with its VR section
   (reset, view options, void colour, close VR), VR as its own mode, scale label.
2. **The pointer for real** + right-click menu + the number pad: from here Luca can sketch,
   extrude and move with tools started from the desktop.
3. **The Y palette and the rest of the ≡ menu** (tabs, workspaces, documents, quick access).
4. **The X panel and the dialogs as panels.**

## 8. Testing

Claude cannot see the headset. Sandbox: `tools/fission180/xr_check.sh` with Monado's simulated
headset and controllers; a test hook drives the controllers (extends the VR view's planned
`test_hands`) and reads VR's state (what the laser hits, which palette is open, which item is
highlighted); the checks run real tools (a sketch line drawn by the simulated pointer, Extrude
dragged) and compare the design afterwards. Luca tries each phase in the headset.

## 8b. Builder check: answers (my calls unless marked)

- **The VR view plan (`plans/2026-12-10-vr-view.md`)**: this design replaces its Tasks 2-8. Its
  Task 2 groundwork (splitting the spike into session / input / scene, the test hook that drives
  simulated hands and controllers and reads VR's state) moves into phase 0, because phase 0's
  sandbox checks need it. Kept items are listed in 6.7; the two-hand pinch reset is dropped
  (reset is in the ≡ menu); grabbing single components is dropped (the Move tool).
- **How far tools may change for the pointer.** Fission's own Python reads `QCursor.pos()` in
  about 24 places (sketch drawing, task dialogs, selection, fillet ...), sizes and hit-tests drag
  handles in desktop pixels, and places value boxes in desktop pixels. Allowed, and still "the
  trick works": one shared pointer module that every one of these asks instead ("where is the
  pointer in this view, and how many mm is a pixel there"), answering the desktop mouse when VR
  is off. That is a mechanical change to shared files, no tool's logic changes. "Fails broadly"
  means tools need their own VR logic; then the design goes back to Luca. Phase 0 counts which.
- **Branches.** Everything stays on `experimental-vr`; `develop` is merged in regularly (as done
  for update lines), so new desktop tools reach VR. The shared pointer module is small so merge
  conflicts stay small. Merging VR back into `develop` is Luca's decision later.
- **Windows that are not the task panel** (message boxes such as "save changes?", combo-box
  lists, the right-click marking menu, which are separate pop-up windows): every Qt window Fission
  opens while VR runs is shown as a panel in VR and clicked through, so nothing modal is ever
  invisible in the headset. File dialogs use Qt's own dialog while VR runs (the native Windows one
  cannot be mirrored). Typing names is a non-goal: Open works (pick a file), Save works, **Save As
  and anything that needs a typed name shows a note in VR to finish it on the keyboard** (a VR
  keyboard is a later step if Luca wants one).
- **The desktop camera and the VR world are separate.** The grips move only VR's world; the
  desktop view keeps its own camera. A tool that turns the desktop camera (a sketch starting face
  on, Fit) changes the desktop only; VR does not jump (a jumping world is sickening in VR). The
  pointer camera is computed from VR's world each event; handle sizes and hit tests during a
  pointer event use the pointer camera's own pixel scale, through the shared pointer module.

## 9. Left to the builder

Arc sizes and spacing, fonts and icon sizes in VR, colours within the theme, the laser's look,
how often panel pictures refresh, the exact animation of a group fanning out, haptic buzzes.

## 10. Unverified

- That Virtual Desktop passes a short ≡ press to the app (Luca: yes) and the touch controller
  profile's buttons through VDXR (the VR view's A / X worked).
- That Monado's simulated controllers can drive every input the checks need.
- The pointer camera trick for every tool (phase 0 answers it).
