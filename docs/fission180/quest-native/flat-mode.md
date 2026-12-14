# Flat mode: the Fission APK on a phone or tablet

## In plain words

The same APK that is VR-only on a Meta Quest now opens **flat** on a phone or tablet: Fission's
normal window fills the screen (landscape) and is used by touch. Same scope as on the Quest:
modeling only. VR is never started on such a device (in that run).

How Fission decides, once, when its window starts:

1. **A person's choice wins.** `F180_DISPLAY=flat` or `F180_DISPLAY=vr` in the environment, or a
   file `display.txt` holding one word (`flat`, `vr` or `auto`) in the app's results folder
   (`Android/data/<package>/files`, reachable over USB), its files folder or its user folder.
2. **A Meta Quest** (Android says the maker is Oculus / Meta): VR, exactly as before. Nothing new
   is asked of the headset.
3. **Anything else:** the VR module is asked whether an OpenXR runtime is there
   (`Fission180XR.probe()`, which needs no OpenGL context). No runtime (a phone: the OpenXR loader
   answers `XR_ERROR_RUNTIME_UNAVAILABLE`), or no VR module in the build: **flat**. A runtime that
   answers: VR.

The choice is never changed later in that run: two OpenGL contexts drawing through gl4es would
break its single state (gl-audit.md risk 2).

## One OpenGL context: the rule chosen, and why

FreeCAD gives every 3D view (one per open design, more with Std_ViewCreate) its own
`QOpenGLWidget`, so its own OpenGL context. gl4es keeps **one** drawing state for the whole program
and caches it (what is switched on, which texture and program are bound): a second context starts
with fresh state that gl4es does not know about, so switching contexts draws wrong, even one after
the other (a closed design's context, then a new design's).

So in flat mode exactly **one** context ever draws Coin, for the whole run: the **flat screen**
(`flat_mode.FlatScreen`, a `QOpenGLWidget` Fission makes once and never deletes). It is Quest
mode's rule with the flat screen in VR's place:

- FreeCAD's own 3D views never make a context (their Show and Paint events, and their Resize unless
  their scroll area takes it, never reach their OpenGL widget: as in Quest mode). They still take
  touches and picks (Coin picks on the processor), keep their real size, and keep their own
  overlays (the ViewCube) painting.
- The flat screen sits inside the 3D view of the design in front, under the view's overlays, lets
  every touch through to the view, and draws that view's design **with the view's own render
  manager** (`getSoRenderManager().render()`: its camera, headlight, background colour and FreeCAD's
  render action with selection highlighting). A Coin sensor on the view's scene and camera asks
  for a new picture whenever either changes.
- Switching designs **hands the screen over**: it moves into the new design's view (same window,
  so the same context: FreeCAD shares OpenGL contexts). A view that closes gives it back first (its
  Hide comes before it is deleted), so closing designs never costs the context.
- quest_gl's guard on each design's scene checks every picture Coin draws: all must be in the flat
  screen's context (`quest_gl.ALLOWED_CONTEXT`); one in another context gives one report line.
- Every off-screen renderer stays off as on the Quest (save thumbnail, Capture Image, Export's
  picture, videos, simulation pictures, Neon self-tests), with the refusals in a phone's words.
- Not drawn in flat mode: FreeCAD's background gradient (a plain colour instead), its own
  navigation cube and axis cross (Fission's ViewCube widget is shown), "on top" annotations drawn
  after the scene (So3DAnnotation). Other OpenGL widgets (a material preview) stay blank.

## Touch, keyboard, Back

- Qt's on-screen keyboard is on: Android's keyboard opens for a text box.
- Qt's own file dialogs (Android's would hand back `content://` addresses FreeCAD cannot open).
- **Back** = Esc: closes the open menu, then the open dialog, then is Esc for the running command
  (a task panel, a sketch in edit). With nothing open, a first press shows "Press Back again to
  quit Fission 180"; a second one within 2.5 s closes the main window FreeCAD's way (it asks about
  unsaved designs). Back is never left to Android (which would end the app without asking).
- Sizes: Qt's high-DPI scaling makes Qt's pixels Android's dp; dialogs are kept on the screen by
  `dialog_fit`. A phone (shortest side under 600 dp) or a tablet is named in the report view.

## The app shell's no-VR status screen

`flat_mode.hide_status_screen()` is the hook: PySide has no Java bridge on Android, so the shell is
asked to provide a native function `f180_status_screen_hide()` (void, no arguments) in one of its
libraries; flat mode looks for it in the app's native libraries once the window is up and logs
what it found. It also writes `display-state.txt` in the results folder (next to the shell's
`install-status.txt`): `flat: window up (why)`, for `adb pull` and as a second way for the shell
to know.

## Checked

- `Fission180Tests/unit/test_flat_mode_core.py`: the choice, Back with a driven clock, words.
- `tools/fission180/android/flat_mode_check.sh [OUT_DIR]`: real FreeCAD on xvfb as a pretend phone
  (`FISSION180_TEST_QUEST_MODE=fake FISSION180_TEST_PHONE=1`): flat chosen, the window on the
  screen, the flat screen draws (its picture is not blank), only it made a context, through a
  second design, closing the design shown and a new one; Back closes a dialog; VR never starts.
- `tools/fission180/android/quest_mode_check.sh`: unchanged, still passes.

Not checkable here: the drawing through gl4es on a real phone (the Linux AppImage uses Mesa
directly). Watch on the phone: the design drawn at all (Qt binds the widget's framebuffer with
the real GLES, behind gl4es: gl4es-proof.md section 4 point 5), touch navigation, the keyboard.
