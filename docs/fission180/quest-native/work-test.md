# Trying the Fission 180 APK on a phone and on the Quest (Luca, 2026-12-14)

One APK for both: on the Quest it opens in VR, on a phone or tablet (no VR) it opens Fission's normal
window. It installs over an earlier Fission 180 APK and keeps its data (same signing key).

## On the phone (Moto G 2025, Android 15)

**Install (no PC needed)**

1. Download the APK on the phone (from the Claude chat, or copy it over USB).
2. Tap it in Files or Downloads, then **Install**. Android asks to allow installs from that app:
   allow, go back, **Install**. If Play Protect warns about an unknown app: *More details* >
   *Install anyway*. If it says "not compatible" or "App not installed", tell Claude the exact words.
3. Recommended: let Fission use the shared Documents folder: **Settings > Apps > Special app access >
   All files access > Fission 180 > Allow**. Then designs go to `Documents/Fission 180 Designs` and the
   memory log to `Documents/Fission 180 Logs/memory.txt`, both visible in the Files app. Without it,
   designs stay in the app's own folder (deleted if the app is uninstalled).
4. Close other apps (4 GB is tight). Open **Fission 180**.

**What should happen**

- First a plain screen: "Fission 180 is starting" with the seconds counting, the app files unpacking (can
  take a few minutes the first time), then the last start step and Fission's last message.
- Then Fission's window, full screen in landscape (Fission itself starts in about 16 s on the Moto G).
- If the start screen stays although nothing changes any more: **long-press it** to hide it (Fission's
  window may be up behind it), and send `Documents/Fission 180 Logs/fission-log.txt`.

**Things to try** (note what works, what doesn't, and roughly how long things take)

1. New design. Sketch a rectangle, give it a size, finish the sketch, Extrude it, Fillet an edge.
2. Turning the view: mouse (wheel zooms; the buttons as on the PC), or touch: one finger orbits, two
   fingers pan, pinch zooms, double tap on empty space fits the design, a long press opens the menu.
3. Save the design, close it, open it again.
4. Android's **Back**: closes a menu or dialog; with nothing open it says "Press Back again to quit".
5. If the mouse's right button acts like Back (you see "Press Back again to quit" instead of a menu),
   tell Claude.

**Tell Claude**

- Did it start, and how long did the first start take?
- Did the 3D area show the design, or stay black or empty? (Black with a working window is the one
  thing only a real phone can show: gl4es on the phone's graphics chip.)
- How slow did it feel (turning the view, an Extrude)?
- Did Android close it by itself?
- `Documents/Fission 180 Logs/memory.txt` (if you gave all-files access): send its lines.

## On the Quest 3

**Install on the headset itself (Luca's way, 2026-12-15: no PC needed)**

1. Download the APK to the Quest (its browser, or copy it into the headset's files).
2. Open it from the Quest's **Files** app: the package installer installs it. Installing a newer
   APK the same way goes over the old one and keeps your designs.
3. In the headset: **Library > Unknown sources > Fission 180**.
4. Optional: if the Quest's settings show an app permission page for Fission 180, give it **All
   files access** (designs then go to the shared Documents folder; without it they stay in the
   app's own folder, safe unless the app is uninstalled).

**Or install from a PC (adb; needed for the recorder below), once in developer mode**

1. The Quest in developer mode (Meta Horizon app on the phone: Menu > Devices > the headset >
   Headset settings > Developer mode).
2. USB-C cable to the PC; in the headset allow USB debugging ("Always allow from this computer").
3. On the PC:
   ```
   adb install -r fission180-fission.apk
   adb shell appops set --uid org.fission180.Fission180 MANAGE_EXTERNAL_STORAGE allow
   ```
   (the second line lets Fission use the shared Documents folder).
4. Start a recorder before opening Fission: `adb logcat -c`, then
   `adb logcat -b all -v threadtime > fission-first-run.txt` (leave it running).
5. In the headset: **Library > Unknown sources > Fission 180**.

**Things to try**

1. VR appears: is the floor grid on your floor, are both controllers drawn, does the laser follow?
2. ≡ > New. Y (the palette) > Create Sketch, a rectangle with the laser, a dimension typed on the VR
   keyboard, Finish Sketch, Extrude 10 mm with the number pad, Fillet an edge.
3. When a tool refuses, a short line under the right controller says why.
4. B (right controller): a tap is Esc; held while clicking adds to the selection.
5. ≡ > Save. Then take the headset off for a minute and put it back on: Fission carries on.
6. ≡ > **Quit Fission 180** (the menu's last row). Start Fission again: it should offer to recover
   anything unsaved.
7. `adb pull /sdcard/Android/data/org.fission180.Fission180/files fission-results`, then stop the
   recorder (Ctrl+C) and send Claude `fission-first-run.txt` and the `fission-results` folder.

**Passthrough (seeing your room)** (needs an APK built after `feat/quest-passthrough`; nothing in the
sandbox can show it, only the headset)

1. Start Fission 180. VR should open with **your real room around the design** (the headset's
   cameras), not a dark void, and no blue floor grid.
2. ≡ (left controller): VR's section starts with **Passthrough: see your room**, ticked. Click it:
   the room goes (a dark void, or your skybox). Click it again: the room comes back.
3. ≡ > **Green screen · Skybox · Smoothing**: **YOUR ROOM > Passthrough** is at the top. Turn
   **Keying** on: Passthrough turns off (the void shows the key colour). Turn **Passthrough** on:
   Keying turns off.
4. Take the headset off for a minute and put it back on: the room is still there.
5. Quit and start Fission again: Passthrough is still as you left it.

Tell Claude: did the room show at the start; any black flicker or black areas where the room should
be; do panels in front of the design look right. If the room never shows, ≡ > **Messages** may say
"Passthrough stopped ..."; with adb: `adb logcat -d -s Fission180 | grep -i passthrough` (lines such
as "passthrough on: the headset's cameras show the room" or "passthrough refused: ...").

## If something goes wrong

- The app closes at once or the window never appears on the phone: create a file `display.txt`
  containing the word `flat` (or `vr` on the Quest) in the app's results folder (with adb:
  `adb shell "echo flat > /sdcard/Android/data/org.fission180.Fission180/files/display.txt"`).
- Anything else: what you did, what you saw, the time. Screenshots help.
