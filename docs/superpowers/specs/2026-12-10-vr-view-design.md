# VR view: design (branch `experimental-vr`)

Status: **draft for Luca's approval.** The spike (a throwaway first version) is built and on the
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
see-through nice to have; live updates later; Virtual Desktop; the experimental branch.

**My proposals** (Luca can change any):

1. **Scale is for the whole design; moving can be per body.** Pinch or grip *on a body* moves that
   body alone; pinch or grip in empty space (or on the design's bounding box handle) moves the
   whole design. Two hands always scale the whole design, so two parts never look the right size
   next to each other when they are not. How: VR builds its own root with one `SoTransform` per
   body above that body's own view provider node (Coin nodes can have several parents), so the
   desktop 3D view is untouched and live updates still come through. Which body a hand holds:
   the nearest body whose bounding box contains the pinch point (then a ray pick if needed).
2. **A scale label always floats above the design**: "1:1" in Fission blue at true size, "2.4x" in
   amber otherwise; it faces you. Snapping to 1:1 gives a short controller buzz.
3. **Your hands are drawn**: small spheres on the thumb and index tips (hands) or a small ring at
   the grip (controllers), brighter while holding. Without see-through you cannot see your real
   hands, and without them pinching in empty space is guesswork.
4. **Reset**: A / X on controllers (as now); with hands, a pinch held for 1 s with both hands
   puts the design back at true size in front of you.
5. **Floor grid** as now, plus a 10 cm ruler bar beside the design (another way to judge size).
   See-through used when a runtime offers it (not VDXR; see section 8).
6. **Smoothness first, threads later**: VR keeps drawing on the GUI thread (Coin is not
   thread-safe) but drops its dependence on Qt's timer: it measures its own frame time and the
   report line says frames per second and dropped frames, so Luca's tests give numbers. A
   render thread is a later step, together with full VR, behind a scene snapshot.
7. **Status on the desktop**: while VR runs, View's VR button shows the scale and frame rate in
   its tooltip, and the report view logs changes (as now).

## 7. Left to the builder

- The exact hand-drawn shapes and colours (follow Fission blue / the Neon palette).
- How the label is drawn (Coin `SoText3` vs a texture); keep it readable at 50 cm.
- Haptics API details (`xrApplyHapticFeedback`), only on controllers.
- Pick tolerances (how near a pinch must be to a body).

## 8. Open questions for Luca

1. Per-body moving (proposal 1): wanted, or is holding the whole design enough?
2. See-through: Virtual Desktop has its own passthrough features outside OpenXR; worth a try with
   Fission's background set to a chroma-key colour, or not needed?

## 9. Tests

- Unit: `xr_math.h` (per-body hold vs whole-design hold, label text, reset gesture timing).
- Sandbox: `xr_check.sh` grows: the label and the grid in the eye picture; a per-body move driven
  by a test hook (`Fission180XR.test_hands(...)`, compiled in, only used by tests) and seen in the
  picture; the desktop 3D view unchanged after VR (its own picture before and after).
- Luca: `docs/fission180/vr-view.md`'s steps and questions.
