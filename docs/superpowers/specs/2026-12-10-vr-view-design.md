# VR view: design (branch `experimental-vr`)

Status: **approved by Luca (2026-12-10: "i agree with the design for the full VR version").** The spike (a throwaway first version) is built and on the
branch; this document is the real feature that follows it.

## 1. Intent

Luca wants to look at his designs in his **Meta Quest 3** at **true size**, so he can judge how
big a part really is before he prints or builds it. He holds the design in his hands (hand
tracking) or with the controllers: moves it, turns it, scales it up to look at details and back
to 1:1.

It starts from a button in the **View** workspace (Fission 180's "only the bodies, on black"
workspace). Luca's longer goal: this becomes the **backbone of a full OpenXR port of Fission**
(the whole app usable in VR), so the architecture must not be a dead end. Live updates (the
headset follows edits as they happen) are wanted *for that later step*; View itself makes no
edits.

Setup: Windows PC, Quest 3 streamed by **Virtual Desktop**, whose OpenXR runtime (**VDXR**)
passes hand tracking to PC apps. 4-hour full builds are fine on this experimental branch.

## 2. Goals, non-goals, anti-goals

Goals:

- G1. One button in View starts VR; the same button, Esc, or leaving View stops it. Clear
  messages when it cannot start (no runtime, no headset, Virtual Desktop not connected).
- G2. **True size by default**, and always obvious whether you are at true size.
- G3. Hold, move and turn with **hand tracking (pinch)** and **controllers (grip / trigger)**.
- G4. Scale with **two hands**; it snaps to exactly 1:1 near true size; one action returns to
  true size in front of you.
- G5. A reference for size in the room (floor grid; see-through when a runtime offers it).
- G6. What the headset shows is the 3D view's **own scene** (the same colours, the hologram
  look when on), so later edits show live without extra work.
- G7. Never crash Fission and never change the design (display only, no undo step).

Non-goals (for now): editing in VR; measuring tools in VR; menus, timeline or browser in VR (the
"full VR" step); multiple people; standalone Quest app; macOS.

Anti-goals (would make it a failure even if it "works"):

- A wrong size presented as true size (any unit or scale slip).
- A design that jumps when grabbed or let go, or scaling that drifts off 1:1 without saying so.
- VR that freezes or crashes the desktop Fission, or leaves the 3D view broken afterwards.
- A second copy of the geometry to keep in sync (kills live updates and the full-VR path).

## 3. Constraints and facts (checked)

- VDXR (source: mbucchia/VirtualDesktop-OpenXR) supports `XR_KHR_opengl_enable` (Fission draws
  with OpenGL), `XR_EXT_hand_tracking`, `XR_EXT_local_floor`, and **only the opaque blend mode**:
  no OpenXR see-through for PC apps. Steam Link (SteamVR) also forwards hand tracking.
- FreeCAD draws with Coin3D in OpenGL on Qt's GUI thread; Coin scene graphs are **not** safe to
  draw on another thread while the GUI thread changes them.
- FreeCAD shares its OpenGL contexts (Qt's global share context), so VR can have its own context
  in the same share group (done in the spike).
- Compiled code can only change through a full build; it lives in `src/Mod/Fission180XR` (the
  quick update and `core_id.sh` treat `src/Mod/Fission180` as Python only).
- Claude cannot see the headset. Everything but the look and feel is tested in the sandbox:
  `tools/fission180/xr_check.sh` (unit tests of the hand math; real FreeCAD with Monado's
  simulated headset; the eye pictures read back and checked). Windows code is syntax-checked
  with a cross-compiler before each full build.

## 4. Approaches considered

| | Approach | For | Against |
|-|-|-|-|
| **A (picked)** | Fission itself speaks OpenXR (C++ module), drawing the 3D view's own Coin scene once per eye | Live updates free; the base for full VR; same look as the 3D view | C++ (full builds); Luca is the only one who can see it |
| B | Python OpenXR add-on (pyopenxr) with its own copy of the bodies | Patch releases | 72-90 fps in Python next to Fission's UI: stutter; a copy of the geometry (an anti-goal) |
| C | A separate VR viewer program the button launches | Crashes stay outside Fission | Another program with a copy of the design; full VR would mean building Fission twice |

Luca picked **A**, with a throwaway spike first. (A Quest-browser WebXR page was dropped early: it
skips the PC and the streaming app, so it cannot grow into full VR.)

## 5. What the spike proved (on the branch now)

- Khronos' loader, built static from `src/3rdParty/OpenXR-SDK`, finds the runtime.
- `Fission180XR` (C++) runs a session in VR's own shared OpenGL context, draws the 3D view's scene
  graph per eye with an `SoFrustumCamera` per eye (asymmetric field of view), stands the design
  up (CAD's Z up = the room's up), centres it, places it at true size in front of you, draws a
  10 cm floor grid, and reads hands (pinch) and controllers (grip / trigger, A / X).
- `xr_math.h`: one-hand carry, two-hand scale and turn about the hands' midpoint, snap to 1:1
  within 6 %, pinch and grip dead bands; 25 unit checks.
- Real FreeCAD + Monado: VR starts from the button, frames run, true size, the eye shows the
  design, the 3D view still draws, stop / restart / leaving View all clean (13 checks).

Not proven until Luca tries it: Windows (WGL) with VDXR, hand tracking for real, smoothness.

## 6. The design (decided by Luca, and my proposals marked)

Decided by Luca: approach A; the button in View; true size first; hands and controllers;
see-through nice to have; live updates later; Virtual Desktop; the experimental branch;
**moving single components** (2026-12-10: "yes move single components"); **a chroma-key
background for Virtual Desktop's own see-through** ("lets add the chroma key").

**My proposals** (Luca can change any):

1. **Scale is for the whole design; moving is per component (Luca: yes).** Pinch
   or grip *on a part* moves that part alone; in empty space it moves the whole design. Two hands
   always scale the whole design, so two parts never look the right size next to each other when
   they are not. What "a part" is matters: in Fission a component (`App::Part`) holds bodies, a
   body's place in the room is its component's placement times its own, and copies of a
   component share one scene node and differ only by their link placement. So the movable unit
   is the **top-level item of the design** (a component, a copy of a component, or a loose body),
   like Fusion's components; VR's own root holds one `SoTransform` per top-level item above that
   item's own node (the whole placement chain under it stays as the 3D view has it, so nothing
   lands in the wrong place; Coin nodes can have several parents, so the 3D view is untouched and
   live updates still come through). VR's root is rebuilt when items are added, removed, shown
   or hidden (a document observer; View already watches the design). Which item a hand holds:
   the nearest whose bounding box contains the pinch point, then a ray pick.
2. **A scale label always floats above the design**: "1:1" in Fission blue at true size, "2.4x" in
   amber otherwise; it faces you. Snapping to 1:1 gives a short controller buzz.
3. **Your hands are drawn**: small spheres on the thumb and index tips (hands) or a small ring at
   the grip (controllers), brighter while holding. Without see-through you cannot see your real
   hands, and without them pinching in empty space is guesswork.
4. **Reset**: A / X on controllers (as now); with hands, a pinch held for 1 s with both hands
   puts the design back at true size in front of you.
5. **Floor grid** as now, plus a 10 cm ruler bar beside the design (another way to judge size).
   See-through used when a runtime offers it (OpenXR's alpha blend; not VDXR).
6. **Smoothness first, threads later**: VR keeps drawing on the GUI thread (Coin is not
   thread-safe); it measures its own frame time and the report line says frames per second and
   dropped frames, so Luca's tests give numbers. *My call for the target:* the headset's own rate
   at 72 Hz (Virtual Desktop's lowest) on Luca's PC with his usual designs, without Virtual
   Desktop's reprojection kicking in. If that fails, the fallbacks in order: a lower eye
   resolution (OpenXR's recommended size times 0.8), then a simpler look in VR (no sorted
   transparency); a render thread with a scene snapshot only with Luca's go (it is the big change
   that touches "never freeze the desktop").
7. **Status on the desktop**: while VR runs, View's VR button shows the scale and frame rate in
   its tooltip, and the report view logs changes (as now).
8. **Chroma key (Luca: yes).** A VR background setting: *dark room* (as now) or *chroma key*.
   With chroma key the background is one flat colour that Virtual Desktop's own passthrough
   replaces with your room; the floor grid is hidden then (your real floor is the reference) and
   the ruler stays. *My calls:* the colour is a setting (default pure green `#00FF00`, magenta
   `#FF00FF` offered too) so it can match what Virtual Desktop keys out; nothing VR draws itself
   (hands, label, ruler) uses a colour near it; the design's own colours are left alone, and a
   design whose colours come near the key gets one line in the report view saying so (the room
   may show through it). Smoothed edges against the key colour can leave a faint fringe; the
   first try is plain, Luca says how it looks. Unverified: which Virtual Desktop versions and
   settings key out a colour in a PC app's picture (Luca checks his).

## 6b. Luca's first headset test (2026-12-11): findings and requests (noted, not started)

What it showed: true size exactly 1:1 against a printed part, pinch / grip / two-hand scaling feel
great, smooth, floor grid good. Facts behind what the video shows (Luca's corrections):
- The yellow outlines are Luca's **Neon Lights "Johnny" theme**, not a selection highlight: leave
  them alone (no "hide the highlight in VR").
- Luca already uses Virtual Desktop's chroma key with the **dark void (black) as the key colour**.
  In the video the design was painted black, so only its yellow outlines stayed (a wireframe look
  he likes); with the default grey look the design was solid. So keying already works with VDXR.

Luca's requests ("dont work on any of this yet, just make note of it"):
- R1. **Choose the void colour**, so he can use different green-screen settings in Virtual
  Desktop. Changes proposal 8: not a two-way "dark room / chroma key" switch but a background
  colour setting (black stays the default since it is what he keys today); the rest of 8 stands
  (nothing VR draws near the key colour; a report line when the design comes near it).
- R2. **A way to close VR from inside VR** (today only the desktop button, Esc or leaving View
  stop it; in the headset there is nothing but the model and the grid). Needs a design: a
  controller button, a hand gesture, a floating button, or more than one.
- R3. **Draw the Quest controllers** (where they really are), above all without the green screen:
  otherwise there is no reference for where his hands are. Replaces / extends proposal 3's small
  ring at the grip; drawn hands for hand tracking stay. Copy behaviour only, never Meta's assets:
  a simple model of our own.
- R4. **View options in VR**, the View workspace's viewing options reachable from inside the
  headset: toggle **Hologram** (View's existing Hologram setting, the same one the desktop button
  switches) and **wireframe**, and the like ("viewing options for the view tab"). Together with
  R1 and R2 this suggests a small in-VR panel (void colour, view options, close VR): how it looks
  and how it is reached waits for Luca (his UI drafts for the full VR port may cover it).

## 7. Order of the work (my calls)

1. **Luca's first try of the spike in the Quest 3 comes first** (the build on `experimental-vr`).
   What it shows on Windows (VR's own OpenGL context with VDXR, real pinches, the frame rate)
   decides the first step: fixes to the spike, in a full build round, before any new feature.
2. Then the proposals in this order: the drawn hands (3), the scale label (2), the ruler (5),
   the chroma key (8, small, and Luca can try it early), the reset gesture (4), frame-time
   numbers (6), moving single components (1, the biggest). Each lands with its sandbox checks and one full build Luca tries.
3. **It stays on `experimental-vr`.** Merging into `develop` and shipping in a beta is Luca's
   decision later; it would bring its own work (the build option on in the installer, a CI job
   for `xr_check.sh` with Monado, the OpenXR licence notice in the installer, CHANGELOG, core
   patch #22's wording), none of which is planned here.

## 8. Left to the builder

- The exact hand-drawn shapes and colours (follow Fission blue / the Neon palette).
- How the label is drawn (Coin `SoText3` vs a texture); keep it readable at 50 cm.
- Haptics API details (`xrApplyHapticFeedback`), only on controllers.
- Pick tolerances (how near a pinch must be to a body).

## 9. Questions answered by Luca

1. Moving single components: **yes** (the movable unit: a top-level component, a copy of one, or
   a loose body; proposal 1).
2. See-through with Virtual Desktop's chroma key: **yes** (proposal 8).

## 10. Tests

- Unit: `xr_math.h` (per-body hold vs whole-design hold, label text, reset gesture timing).
- Sandbox: `xr_check.sh` grows: the label and the grid in the eye picture; a per-body move driven
  by a test hook (`Fission180XR.test_hands(...)`, compiled in, only used by tests) and seen in the
  picture; the desktop 3D view unchanged after VR (its own picture before and after).
- Luca: `docs/fission180/vr-view.md`'s steps and questions.
