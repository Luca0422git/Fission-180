<!-- A copy of docs/fission180/render.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# The RENDER workspace: photo-like pictures of a design

A picture that looks like a photo: real light, shadows, reflections, glass you can look through. It is worked out
on your own computer, by the renderer Cycles (the one Blender uses, made by the same people, under the Apache-2.0
license). Nothing is uploaded.

## How to make one

1. Workspace menu (top left, **DESIGN**) > **Render**. The ribbon shows one tab, RENDER.
2. Turn and zoom the 3D view until it shows what the picture should show.
3. **SETUP > Scene Settings**: the light, the background, the floor, the camera. **Generate Preview** makes a small
   picture with them in the dialog. OK keeps the settings in the design (one Undo takes them back).
4. **RENDER > Render**: size, quality and file, then OK. A bar moves; **Stop** gives up and leaves no file. The
   finished picture opens in a window of its own.

Undo (Ctrl+Z) while a picture is made closes the dialog; the picture is finished all the same and shown.

The colors and materials are the ones of **Appearance** (it is on the RENDER tab too): paint, plastic, chrome, brushed
metal, glass and wood look like what they are. What is hidden in the browser is not in the picture, and a **Section
Analysis** that shows cuts the bodies in the picture as it does in the 3D view (without its hatch lines).

An AI app does the same with its tools `scene_settings`, `render_lamp`, `render_picture`, `canvas_render` and
`render_turntable`.

## The picture in the 3D view: In-canvas Render

**IN-CANVAS RENDER > In-canvas Render** lays the picture over the 3D view: rough after a moment, then finer from second to
second. Turn and zoom as usual: while the view moves you see the ordinary one, and the picture starts again when it
rests. It also starts again after a new color, another Scene Setting (while its dialog is still open), a lamp, Undo, or a body
shown or hidden. The bar at the bottom says the time, and how fine the picture is in light paths per pixel: 48 is as
fine as Draft, 160 as Standard, and at 640, as Final, it is finished.

- **Pause** frees the processor and keeps the picture; **Save Picture** saves what you see; **Stop** gives the ordinary view back.
- It waits while a dialog of a modeling command is open, while Render makes a file and while another design shows. Leaving
  the workspace ends it.
- With the floor it takes about twice as long to get as fine: turn **Ground Plane** off while you try things.
- It fills the 3D view: Scene Settings' Aspect Ratio is for picture files.
- The picture has at most 1.5 million pixels. On a bigger view it is shown enlarged, and the bar says so: use **Render**
  for a picture of any size.

## A picture of every configuration

In a design with a Configuration Table the Render dialog has two lines more:

- **Configurations**: Active Only, All, or **Choose...** (tick the rows). There is one picture for each, named
  `<your file>-<configuration>.png`, with the same light and from the same side. The design stays on its configuration.
- **Size in the Pictures**:
  - **The Same in All** (the normal choice): one camera stands where every row fits in, so a part twice as long is
    twice as long in its picture. Right for showing sizes next to each other.
  - **Each Fills Its Picture**: the camera moves for each row; a small one is shown as big as a big one.
  - **As the 3D View**: the camera stays exactly where the 3D view is; what stands out of it is cut off.

The window at the end has a list to go from one picture to the next. A configuration that cannot be made (a hole that
does not fit any more, for example) is named there with its reason; the others are made all the same. **Stop** keeps the
pictures that are finished. All rows are read before the first picture is begun; if you start another command during
that time the pictures are stopped, later it no longer matters.

## Scene Settings

The small picture at the top is made only when you click **Generate Preview** (the same in **Lamps**): never by itself, because
a big design takes a while each time. While it is made the button says **Stop**, the line under it says what is being done and
for how long, and you can go on changing settings. When you change something afterwards, or turn the 3D view, the picture
turns pale and says that it is out of date; click the button again for a new one. Want to see every change at once? Start
**In-canvas Render** first: the 3D view then shows the settings while the dialog is open.

| Setting | What it does |
|---|---|
| Environment | The light: Studio Softboxes (good for nearly everything), Even White, Light Tubes, Dark Studio, Sunny Day (hard shadows), Cloudy Day (soft ones), Evening Sun. All of them are computed by Fission 180, none is a photo. **Own Picture**: see below |
| Rotation | Turns the light around the design. Or drag the strip that shows what is around it |
| Brightness | 100 % is normal: white paper looks white |
| Background, Color | One color, or the environment itself |
| Ground Plane | A floor under the lowest point of the design, that shows its shadow |
| Reflections | The floor is polished |
| Surface Relief | Wood, knurls, carbon, leather, cloth and brushed metal have real heights, see below. Off: colors only |
| Camera | As the 3D view, or always orthographic, or perspective with a Focal Length (short: wide angle; long: flat and calm) |
| Exposure | +1 makes the picture twice as bright |
| Depth of Field, Focus, F-Number | Only what is as far away as the point in focus is sharp. Click that point on the design. A small F-Number (2) blurs much, a large one (16) little. The lens is a real one in real millimetres: a small part taken from near blurs more than a machine. An orthographic view is blurred as by a 50 mm lens |
| Aspect Ratio | The picture's shape, 16:9 for example |

### Your own surroundings

Environment > **Own Picture** (or **Choose Picture...**) takes a picture of a room or a landscape as light and background: `.hdr`
and `.exr` files hold the true brightness of lamps and sun and light best; a JPEG or PNG works too, but its lamps are only
as bright as white paper, so its shadows are soft. The picture is kept in the design (made smaller, at most 2048 x 1024): you
can move or delete the file.

- Twice as wide as high: it is taken as all that is around (360 x 180 degrees), as cameras for this make them.
- Wider: a panorama all round. Above and below it goes on in the color of its edges.
- Anything else, an ordinary photo: it is put behind the design, and its mirror image in front.

At 100 % Brightness its light is set so that white paper on the ground is white, however dark or bright the picture is.

### Lamps

**SETUP > Lamps** places soft boxes (large, soft shadows) and spots (a cone of light, sharp shadows). **Add** one, click the point of the
design it is to shine at, and say where it stands: Direction (from the front to the right: 90 is the right side), Height
Angle, Distance. Its lines show in the 3D view. **Brightness** is measured at the point it is aimed at: 100 % alone makes white
paper that faces the lamp white, from near and from far. The Environment shines as well: take Dark Studio, or turn its Brightness
down, to see the lamps. A lamp itself is not in the picture, only its light and its reflections.

## Surfaces with relief

The patterns of the appearances are real heights in millimetres at 100 % Scale: a knurl has grooves of 90 degrees 1.41 mm
apart and 0.6 mm deep, leather creases 0.2 to 0.4 mm, carbon tows 2 mm wide under smooth lacquer, oak pores of 0.1 mm. A pattern
laid twice as large (Scale 200 %) is twice as deep. Brushed metal and carbon stretch the reflection of a lamp across
their strokes, as the real ones do. The heights turn the light; they do not change the body: the outline of a knurled handle
stays smooth, and nothing of it is in an export.

## Turntable

**RENDER > Turntable** makes pictures (36, one every 10 degrees) or an MP4 video of the design turning once round, while camera and
lamps stand still. It makes a small piece first and says how long the whole will take, before you start. The pictures go
into a folder (`frame_00001.png` ...), and a window shows the design turning. Would the design leave the picture while it
turns, the camera stands further back. **Stop** leaves nothing.

## How long it takes

It depends on the computer's processor (the graphics card is not used), the size and the quality. Worked out from what
was measured (0.3 million light paths per second for each processor core, with the floor):

| Picture | 4 cores | 8 cores |
|---|---|---|
| Draft, 640 x 480 | 12 seconds | 6 seconds |
| Standard, 1280 x 720 | 2 minutes | 1 minute |
| Final, 1920 x 1080 | 18 minutes | 9 minutes |

The floor's shadow makes it about three times slower: turn **Ground Plane** off when you do not need it. Smooth, dull
surfaces are done sooner than the table says, glass takes longest. A big design is read first, by a second program beside the window, which goes on answering. You can work on in another design meanwhile, and even
close the design: once it was read, its picture is finished and shown. (Closing Fission 180 gives it up.)

The picture is a PNG file, or a JPEG when its name ends in `.jpg` (no transparent background then). When it cannot be saved where you wanted it (the disk is full, a stick was pulled out), it goes into
your own folder, and a message says where.

## If the commands are greyed

The renderer is a program of its own in the folder `fission180-renderer`. A build of Fission 180 made before the
renderer was added does not have it; then **Render** and **Scene Settings** are greyed and their tooltips say why.

On a **Quest headset** and an **Android phone** there is no renderer, so the Render workspace is not offered there: the
workspace menu says that it is on the PC. A design with scene settings and lamps opens there and keeps them.

**In a PC's VR** Render works: **≡ > Render**, then **Y** for its tools. The dialogs and the finished picture are panels in the
headset. The picture shows the design as the 3D view of Fission's window has it, not as your head sees it, and **In-canvas
Render** shows its picture in that window only (a message says so). In **Lamps**, point at the design and pull the right
trigger to aim the lamp there; the lines that show where a lamp stands are in the window only.

To add it by hand to a build that lacks it (Windows and Linux):

1. On GitHub, open the repository, click **Actions**, then **Fission 180 renderer** in the left list, then the newest
   run with a green check mark.
2. Under **Artifacts** download `fission180-renderer-windows-x64` (or `-linux-x64`): about 70 to 80 MB. GitHub wants you
   signed in for that, and deletes it 90 days after the run.
3. Unzip it into Fission 180's data folder, so that there is
   - Windows: `%APPDATA%\Fission180\Fission180\fission180-renderer\cycles.exe`
   - Linux: `~/.local/share/Fission180/Fission180/fission180-renderer/cycles`

   The tooltip of the greyed command names the folder on your computer exactly.
4. The commands wake up by themselves within a few seconds.

Another place can be named in the environment variable `FISSION180_RENDERER`.

## What it cannot do

- Render on the graphics card.
- Cut out what a pattern shows as holes (the meshes): they are dark, not open.
- Show sketches, and threads that are not modeled: such a thread is only marked on the body, so it looks smooth (the
  dialog names the body). Tick **Modeled** in its step to see it.
- Show a body that Opacity Control makes see-through without grain in Draft quality: take Standard or Final for it.
- More than 6 million triangles (12 million for all configurations together): hide some bodies or reduce the mesh
  bodies, or render fewer configurations at a time; it says so.

How it works inside: [dev/briefs/track-f.md](dev/briefs/track-f.md) and [dev/briefs/track-f2.md](dev/briefs/track-f2.md). What the renderer is made of, and the licenses:
[third-party.md](third-party.md).
