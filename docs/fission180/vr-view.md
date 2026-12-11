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

- The split (since the full VR port, `docs/superpowers/plans/2026-12-11-vr-port.md`): the C++
  module is thin and general; everything else is Python, so later fixes ship as quick updates
  without a full build.
  - **C++** (`src/Mod/Fission180XR/`, the Python module `Fission180XR`): the OpenXR session; every
    input read once per frame (head, both controllers' buttons, sticks, grip and aim poses, tracked
    hands' joints); drawing a Coin scene that Python builds (the "room") once per eye under its own
    camera; the background colour; the controllers' buzz. `xr_view.cpp` (session, input, drawing),
    `xr_math.h` (vector maths, unit tested), `module.cpp` (`probe`, `start`, `wait`, `render`,
    `set_background`, `haptic`, `info`, `stop`, `status`, `snapshot`: contract C1 in the plan).
  - **Python** (`src/Mod/Fission180/fission180/vr_*.py`): VR's own OpenGL context (shared with the
    3D views), the frame timer (`wait()`, then `render()` in a `finally`), the room (lights, floor
    grid, the design, menus, drawn controllers), what every control does, holding and scaling.
    `view_ui.py`: the VR button.
- `src/3rdParty/OpenXR-SDK/`: Khronos' OpenXR loader (Apache-2.0), built static.
- Tests: `tools/fission180/xr_check.sh` (`--install` for the packages): 1. the vector maths;
  2. the module built against the FreeCAD AppImage's Coin; 3. real FreeCAD with Monado's
  simulated headset: 3a the module's own API with Monado's simulated controllers
  (`Fission180Tests/gui/xr_api_gui.py`), 3b the VR view (`Fission180Tests/gui/vr_gui.py`).
