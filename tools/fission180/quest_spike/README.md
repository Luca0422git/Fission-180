# Fission 180 on the Quest: graphics test (W1)

Proves that Coin, FreeCAD's 3D engine, draws through **gl4es** (desktop OpenGL on OpenGL ES) the way
Fission needs, and builds a small Quest app (APK) that shows real designs in the headset with it.
Results and the reasoning: `docs/fission180/quest-native/gl4es-proof.md`. Plan:
`docs/superpowers/plans/2026-12-14-quest-native.md`.

| Script | Does |
|-|-|
| `fetch_sources.sh` | gl4es and Coin 4.0.9 at pinned commits, with `patches/` applied (into `.fission180-cache/quest-spike/src`) |
| `make_scenes.sh` | 4 real designs exported from FreeCAD 1.1.4 as plain-Coin scenes (`export_scenes.py`) |
| `build_linux.sh` | gl4es, Coin (gl4es and desktop GL), the pixel check, the headset app for Monado |
| `check.sh [--build]` | pictures desktop GL vs gl4es, the trap, no plain GL imports, the app on Monado |
| `build_apk.sh` | the Quest app: gl4es + Coin + app for arm64 with the NDK, Khronos' loader, APK, signed |
| `check_apk.sh APK` | packaging, 64-bit ARM, every needed library available, no plain GL imports, signature |

The two rules everything rests on (`src/f180_gles.h`):

1. Every GL call of Coin, FreeCAD and the app is a gl4es-only name: gl4es exports `f180_glXxx`
   (`patches/gl4es-f180-names.patch`) and everything is compiled with the generated
   `f180_gl_names.h` force-included. Android's own libGLESv2 can never answer one of them.
2. OpenXR's swapchain images are attached with the **real** `glFramebufferTexture2D` on a
   framebuffer gl4es made: through gl4es they are replaced by an empty texture of its own.

Install on a Quest in developer mode: `adb install -r fission180-quest-graphics-test.apk`, then
Library > Unknown Sources > "Fission 180 Quest test". More designs: `adb push X.iv
/sdcard/Android/data/org.fission180.questspike/files/scenes/`. Numbers: `adb pull
/sdcard/Android/data/org.fission180.questspike/files/results.txt`, `adb logcat -s Fission180`.
