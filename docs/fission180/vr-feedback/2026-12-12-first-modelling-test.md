# Luca's first modelling test in VR (2026-12-12, version 0.1.0-beta.4.3.2.vr.2.1)

"First off, this is great. It's smooth, it works." Quest 3, Virtual Desktop. He turned Virtual
Desktop's green screen off for the rest of the test because it made the tools hard to use.
His notes, kept close to his words (more to come: "I have more stuff to add"):

## Green screen
- Black is keyed out, so everything black in Fission's tools and numbers is replaced by the room:
  fine for viewing, unusable for modelling. "We need a color that appears nowhere else in Fission"
  (hard with Neon Lights' colours), so: "a color selection wheel or sliders to select the different
  amounts of red, green, and blue. That's technically how virtual desktop does it. So if we're
  able to match the values, then we would have a perfect green screen."

## Smoothing
- Dragging the workspace with the controllers is jittery: "there's no smoothing on my controller
  inputs ... any little jitter of your controller causes your entire workspace to jitter. So there
  has to be some sort of smoothing."
- "Same thing with the pointer. If I want to select points accurately, I'm going to have some
  smoothing on the pointer."

## The Y toolbar palette
- "Works very well, except using the thumbstick is a little bugged": no indication of where the
  thumbstick points, so no reference for which tool is selected.
- His left stick drifts, which makes the stick selection jump into the drop-down (second ring).
  "Remove the functionality of being able to select the drop down with the joystick. Only with the
  pointer can you open the drop down, and then you can select the options from the drop down using
  the joystick."

## Modelling
- "None of the in-workspace UI models load": no arrows (Move, Extrude), no construction planes, the
  axis tool has no way to revolve. "Creating a sketch is practically impossible, because there is
  no way of selecting the X, Y, or Z plane. They exist, I just can't see them." He wants the arrows
  to drag the model: "something that I would really like".
- Faces can be selected, but the face under the pointer does not highlight (its edges do), so it
  is hard to know which face is picked.
- The dot at the end of the pointer is too big: "shrunk down maybe 60%".

## Dialogs and the number pad
- Dialogs (Create Sketch, Extrude ...) float where they would on the flat screen; he wants them
  "connected to my left controller ... align that box to the left side of the left controller".
- The number pad should show up "in between the controller and the selection wheel of all the
  tools. There's some empty space that it could fit in."
- Design rule: "I want all the dialog boxes and options to be anchored to the left controller."
- Number pad: show the operations by default (no button for them); the operations only work after
  a number is typed, so no negative numbers ("which sucks if I want to extrude into a body"); the
  equal button should be an Enter button.

## Second batch (same day, while modelling)

Picture: `2026-12-12-sketch-in-vr.jpg` (Neon Lights; a sketch on the box's top face shows only as
scattered dots, its lines are not visible; the drawn controllers are the stick and ring).

- **Controllers**: "they aren't Quest controllers at all": make them look like Quest controllers
  ("maybe even take a model from a free model website"), "not the shitty stick in a ring". Quest
  controllers have capacitive touch: a touched button should light up even when not pressed. "The
  controller should react to how I'm pressing it, how I'm moving it. Maybe some smoothing on the
  controllers too."
- **Toolbar ring size**: a tab with few groups (UTILITIES) gets a much smaller ring than SOLID: all
  rings the same size, as big as SOLID's.
- **Neon Lights in VR**: "I don't have any complaints."
- **UI facing**: the toolbar turns to face him when he turns the controller; make the toolbar "and
  all the UI elements static to wherever the controller is rotated. I don't want it to follow my gaze."
- **Extrude**: it takes two clicks to select a face.
- **Number pad in sketches** (2-point rectangle, any multi-point shape): "entirely broken":
  - the shape follows the pointer while he uses the pad (it should stay put; anchoring the pad to
    his hand might fix it);
  - no way to get to the second value (only the height, not the width);
  - only one digit goes in ("I can only say up to 9 millimeters").
  Outside sketches the pad works.
- **Sketches** don't show their lines (the picture): maybe the same cause as the missing arrows.
- **Scale label** (1:1, 3x) floats and gets in the way: show it on the right controller, as a status
  display.
- **Floor grid**: good in View, but it fights the sketch planes while building: only in the View
  workspace.
- **Something to look at** in the void: "maybe a skybox", with a toggle: a vaporwave skybox, a
  matrix one with falling text, a gradient, "maybe a geometric city. Nothing crazy. Nothing that's
  going to take away from GPU and CPU resources."

## Third batch (2026-12-13, after 0.1.0-beta.4.3.2.vr.2.2)

Luca: "the update is awesome. It works really well, but there's a few things that need to be
fixed." Pictures: `2026-12-13-vr22-7.jpg` (View mode) to `-13.jpg`.

1. **Controllers a tad small** ("they look good. Only issue is that they're just a tad bit
   small", pictures 8-11: the real controllers in passthrough behind the drawn ones). Measured on
   picture 11 (face on): the real face plates are about 14-16 % wider than the drawn ones and sit a
   little higher. Meta's model is true size, so first find out whether only the controllers are
   off (their pose) or everything VR draws looks small (asked Luca: a real ruler against VR's
   10 cm ruler).
2. **The scale on the right controller is read at a bad angle** (picture 12: the left controller
   held facing him with the palette facing him; the right one tilted forward to read "1:1"). "The
   scale should be viewable at a more reasonable angle like my left controller."
3. **Sketch dimensions show no values** (picture 13): "the measurement lines that show up does not
   have a value attached to them. So they just appear like white rectangles next to my sketch."
4. **View mode shows the 10 cm ruler** (picture 7): "In view mode, it should only be the bodies
   that are viewable."
5. **Smoothing, as he means it**: "moving the workspace around is still not smooth enough ...
   Instead of the controllers being smoothed, the workspace should lag behind the movement of the
   controller. Same thing with the pointer. The pointer should have weight to it. Slightly lag
   behind where the controller is actually pointing. I find that the strong setting of the
   smoothing should probably be the default." So: the drawn controllers exactly at the hands
   (raw); the world follows a grab with weight (lags, settles); the laser has weight (lags behind
   the aim); Strong is the default.
