<!-- A copy of docs/fission180/vr-view.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# The VR view (experimental, branch `experimental-vr`)

The View workspace gets a **VR** button: your design in your VR headset, at **true size**, which
you can hold, turn and scale with your hands or controllers. It is a first test ("spike"): it
works, but it is rough. The full design comes next
(`docs/superpowers/specs/2026-12-10-vr-view-design.md`).

## Trying it (Windows, Meta Quest 3, Virtual Desktop)

1. Get the VR version through Fission's own updates: Fission 180 Diagnostics (press S, type
   "diagnostics") > **Experimental update lines** on, then Preferences > **Updates from** >
   **Experimental: VR** > OK > **Update now** (`docs/fission180/quick-update.md`).
2. On the PC, open the **Virtual Desktop Streamer**. In its settings, make **VDXR** (Virtual
   Desktop's own) the OpenXR runtime, and turn on forwarding **hand tracking** to PC apps if you
   want to use your hands (the exact names depend on your Virtual Desktop version).
3. Put the headset on, open Virtual Desktop and connect to your PC. Stay on the desktop view.
4. In Fission 180, open a design, then go to the **View** workspace (workspace menu > View).
5. Press **VR** (top left, next to the hologram button). Virtual Desktop switches to Fission
   180's VR view.

In the headset:

- The design starts **at true size**, about an arm's length in front of you, over a floor grid
  of **10 cm squares**.
- **Hold it**: pinch (thumb and index finger) with hand tracking, or squeeze the grip or trigger
  on a controller. Move and turn your hand: the design follows.
- **Scale it**: hold it with both hands and pull them apart or together. Near true size it snaps
  back to exactly 1:1.
- **Back to true size in front of you**: A or X on the controllers.
- **Stop**: press VR again, press Esc, or leave the View workspace. Ending the app from Virtual
  Desktop's menu stops it too.

Fission 180's report view (View > Panels > Report view) has lines starting
`[Fission 180] VR view:` that say what was found: the runtime, the picture size, whether
see-through is offered, whether hand tracking is there, the size you are looking at.

## What to tell Claude

- Did it start? If not, the message in the box (and the report view lines).
- Does the design look right: the right way up, the right size (hold a ruler or a known part
  next to it), lit sensibly?
- Do pinch and grip feel right? Too sensitive, not sensitive enough?
- Is it smooth, or does it stutter? (The VR view runs on Fission's main thread for now.)
- Do you see the floor grid at your real floor?

## Known limits of this first version

- **No see-through.** Virtual Desktop's OpenXR runtime only offers an opaque view to PC apps
  (checked in its source: one blend mode, opaque). Fission asks for see-through when a runtime
  offers it, so it would work with one that does. Virtual Desktop has its own passthrough modes
  that may still work on top; untested.
- **Whole design only.** You hold the whole design. Moving single bodies is for the full version.
- **No scale label in the headset yet.** The report view says the scale.
- **The 3D window keeps working**, but Fission's window can feel less smooth while VR runs (the
  VR pictures are drawn on the same thread).
- Linux: works with a GLX desktop (`QT_XCB_GL_INTEGRATION=xcb_glx`); Wayland is not supported.

## How it is built (for the next developer)

- `src/Mod/Fission180XR/` (C++): `xr_view.cpp` (OpenXR session, one picture per eye drawn by
  Coin from the 3D view's own scene graph, hands and controllers), `xr_math.h` (holding and
  scaling, unit tested), `module.cpp` (the Python module `Fission180XR`).
- `src/3rdParty/OpenXR-SDK/`: Khronos' OpenXR loader (Apache-2.0), built static.
- `src/Mod/Fission180/fission180/vr_view.py`: VR's own OpenGL context (shared with the 3D views),
  the frame timer, messages. `view_ui.py`: the VR button.
- Tests: `tools/fission180/xr_check.sh` (hand math, the module built against the FreeCAD
  AppImage's Coin, and real FreeCAD with Monado's simulated headset; `--install` for the
  packages). `Fission180Tests/gui/vr_gui.py` is its GUI part.
