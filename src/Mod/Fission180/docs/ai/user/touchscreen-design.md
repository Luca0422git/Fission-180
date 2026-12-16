<!-- A copy of docs/fission180/touchscreen-design.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Touchscreen in the 3D view: design

Status: approved by Luca 2026-11-23 ("ok. thats fine. Just fucking do it").

## Why

Luca's CachyOS laptop has a touchscreen (he also uses Fission 180 on Windows). He wants to move
around a design with his fingers: "panning around while using the touchscreen ... That and
Zoom." Today Fission 180 only knows the mouse and the touchpad (touchpad_ui.py: two fingers on a
touchpad pan, a pinch zooms). On a touchscreen Qt turns one finger into a left mouse button, so
a finger drag draws a selection box and two fingers do nothing useful.

## What the fingers do (Luca's choices)

In a 3D view:

| Touch | Does |
|---|---|
| One finger dragged | orbits (turns) the view, as the mouse's orbit does (Constrained / Free and the pivot as set) |
| Two fingers dragged | pans |
| Two fingers pinched / spread | zooms, about the point between the fingers |
| One finger tapped | a left click there (selects; a double tap is a double click) |
| One finger held still about half a second | a right click there (the right-click menu) |
| Two fingers tapped together | a right click between them |

## Goals, non-goals, anti-goals

- Goals: the table above, on Linux (X11 and XWayland: the AppImage runs through xcb) and
  Windows, in every 3D view of a design.
- Non-goals: touch in panels, the browser, dialogs and menus (Qt already turns a tap into a
  click and a finger drag into scrolling there); a pen or stylus; three-finger gestures; an
  on-screen keyboard.
- Anti-goals: the mouse and the touchpad behave exactly as before; a tap never orbits a little
  (a finger has to move a few pixels before a drag starts); nothing changes in the looks.

## Approaches (Luca picked A)

- **A. Fission 180 reads the touch points itself.** The 3D view's drawing area accepts Qt's
  touch events; a pure module decides tap / long press / one-finger drag / two-finger
  pan-pinch / two-finger tap from the points and times; the window part moves the camera with
  the helpers the navigation bar and the touchpad already use (navigate_ui.pan_by,
  touchpad zoom at a point, orbit_ui's orbit) and sends taps and right clicks as mouse
  clicks. Full control over Luca's layout, the same on Windows and Linux, testable with
  simulated touch events.
- B. FreeCAD's own gestures (the viewer grabs Qt's pan and pinch gestures): only FreeCAD's
  "Gesture" navigation style reacts to them, which would change the mouse; Qt's pan
  recognizer behaves differently per platform; no one-finger orbit.
- C. Leave one finger to Qt's mouse emulation: a one-finger drag stays a selection box.

## My calls (to check)

1. **Sketches and commands:** while a sketch is being edited or a command's dialog is open,
   one finger works exactly like the mouse (a tap clicks, a drag drags a handle: Extrude's
   arrow, Move's triad, any kind; picks faces; draws a selection box); two fingers still pan
   and pinch, and dragging the ViewCube with a finger orbits. Orbiting a sketch by accident
   while drawing would be worse than not orbiting it at all, and no single test tells every
   kind of drag handle under a finger. (Changed 2026-11-23 from "a drag that starts on a
   handle drags it": Luca approved the design with "just do it".)
2. **No command open:** one finger dragged orbits.
3. **Thresholds:** a drag starts after 8 px of movement; a long press is 500 ms with the
   finger within 8 px; a two-finger tap is both fingers down and up within 300 ms, moving
   less than 8 px; a pinch starts when the fingers' distance changes by more than 8 % and
   more than 24 px (so a two-finger tap or pan never zooms), and from then on a change of
   the distance back and forth by less than 6 px is ignored (Luca on a real screen,
   2026-11-23: two-finger pans shook and zoomed in and out). Fingers apart make the model
   bigger, as much as their distance grows.
   Changing from one finger to two mid-gesture switches to pan/pinch, never back to orbit.
4. **Switch:** Preferences > General > Navigation gets "Touchscreen: On / Off" (On by default;
   Off gives Qt's old behaviour).

## Left to the builder

The exact Qt plumbing (WA_AcceptTouchEvents on each 3D view's QOpenGLWidget, the event filter,
how a synthesized click reaches FreeCAD: a mouse event sent to the viewer, as
FreeCAD's OverlayManager::interceptEvent does), how a drag handle is recognized under the
finger, and the tests: unit tests of the pure classifier and a GUI scenario driving each
gesture with simulated touch events (QTest touch sequences). Luca checks it on the real screen.

## Phones and tablets (flat mode, 2026-12-14)

The Android app opens "flat" on a phone or tablet (no VR): the normal Fission window, used with
fingers. Flat mode calls `touch_input.install(main_window)` (`fission180/touch_input.py`, the
pure part `touch_input_core.py`); a PC and the Quest never call it, so nothing above changes
there. On top of the table above:

| Touch | Does |
|---|---|
| One finger dragged, starting on a drag handle (Extrude's arrow, a ball, the angle disc) | drags the handle, like the mouse |
| One finger dragged anywhere else | orbits, also while a command's panel is open (in a sketch one finger stays the mouse) |
| Double tap on empty space | fits the design in the view (on the model it is a double click) |
| A finger drag in a panel or list (browser, timeline, a command's panel, Change Parameters, drop-downs) | scrolls it (Qt's QScroller); a tap there still clicks |

- The limits are in millimetres of the screen, read from its dots per inch: a drag starts after
  1.6 mm (on a phone's sharp screen 8 pixels is half a millimetre, and every tap would orbit),
  a double tap's second tap may land 6 mm away, a pinch starts after 4 mm. Never below the PC's
  pixel limits.
- FreeCAD's pick radius becomes 2 mm, so a finger can hit an edge or a point; the value before
  is kept and given back by `touch_input.remove()`.
- While a finger drags a handle Fission counts the left button as held (the handles end a drag
  when the button is up, and the mouse events Fission sends for a finger never change Qt's own
  button state).
- Tests: `Fission180Tests/unit/test_touch_input_core.py` (the limits, a driven clock, every
  gesture with a phone's limits) and the GUI scenario `flat_touch` (real FreeCAD pretending to be
  a 420 dpi touch screen: a tap selects a face, a drag orbits and keeps the selection, two
  fingers pan, a spread zooms, a long press opens the marking menu, a double tap fits, a drag on
  Extrude's arrow changes the distance, a list scrolls under a finger and a tap there clicks).
