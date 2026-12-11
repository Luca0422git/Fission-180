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
4. In Fission 180, open a design.
5. Start VR: **UTILITIES > UTILITY > VR**, or the View workspace's **VR** button (top left, next
   to the hologram button). Virtual Desktop switches to Fission 180's VR view.

In the headset:

- The design starts **at true size**, about an arm's length in front of you, over a floor grid
  of **10 cm squares** (the grid stays on the floor whatever you do with the design). A
  **10 cm ruler** stands beside the design, and a **label above it** says **1:1** in Fission blue
  at true size; at any other size it says how big (for example **2.4x**) in amber.
- Your controllers are drawn where they are (simple shapes of our own), and the right one has a
  laser.
- **Move the whole world**: squeeze a grip (or pinch, with hand tracking) and move your hand.
- **Zoom it**: squeeze both grips and pull your hands apart or together. Near true size it snaps
  back to exactly 1:1, with a short buzz.
- **The left controller's buttons** open its panels (they come with the next updates): **X** the
  browser and timeline, **Y** the toolbar palette, a **short press of ≡** the menu (holding ≡ is
  Virtual Desktop's own menu), the **left trigger** closes what is open.
- VR keeps running when you switch workspaces.
- **Stop**: VR (the command or View's button) again, Esc in the View workspace, closing the
  design, or ending the app from Virtual Desktop's menu.

The void colour (what VR shows where there is nothing) is black, so Virtual Desktop can key it
out; green, blue, magenta and white are the other choices (the VR menu will offer them; the
setting is `VRBackground` in Fission 180's parameters).

Fission 180's report view (View > Panels > Report view) has lines starting
`[Fission 180] VR:` that say what was found (the runtime, the picture size, whether
see-through is offered, whether hand tracking is there) and, every 10 seconds, the frames per
second and the scale you are looking at.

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
- **Whole world only.** The grips move the whole world. Moving single bodies will be the Move
  tool's job, driven by the laser (the next updates of the VR port).
- **The 3D window keeps working**, but Fission's window can feel less smooth while VR runs (the
  VR pictures are drawn on the same thread).
- Linux: works with a GLX desktop (`QT_XCB_GL_INTEGRATION=xcb_glx`); Wayland is not supported.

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
  `vr_menus`, `vr_panels`, `vr_keypad`, `vr_pointer` in that order, render), the `Context` every
  layer gets. A layer that raises is switched off with one line in the report view.
- `vr_room.py`: the scene (head light, floor grid, the world with the 3D view's own scene graph,
  ruler, scale label, controllers, laser, finger tips); `vr_math.py`, `vr_input.py`,
  `vr_app_core.py`, `vr_room_core.py`, `vr_settings_core.py`: the pure parts, unit tested;
  `vr_settings.py`: the void colour and resolution scale in FreeCAD's parameters.
- The command `Fission180_VR` (`commands.py`, UTILITIES > UTILITY); `view_ui.py`: View's VR button.
- Tests: the unit tests (`Fission180Tests/unit/test_vr_*.py`); the GUI scenario `vr_app` (the
  whole app with a pretend headset, `Fission180Tests/gui/fake_xr.py`, and pretend controllers,
  `vr_drive.py`; the steps are in `vr_app_steps.py`); `tools/fission180/xr_check.sh` (the C++,
  the module built against the FreeCAD AppImage's Coin, and real FreeCAD with Monado's simulated
  headset: 3a the module's own API with Monado's simulated controllers
  (`Fission180Tests/gui/xr_api_gui.py`), 3b `Fission180Tests/gui/vr_gui.py` runs the same steps
  as `vr_app` with the real module and looks at the pictures).
