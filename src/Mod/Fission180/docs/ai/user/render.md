<!-- A copy of docs/fission180/render.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# The RENDER workspace: photo-like pictures of a design

A picture that looks like a photo: real light, shadows, reflections, glass you can look through. It is worked out
on your own computer, by the renderer Cycles (the one Blender uses, made by the same people, under the Apache-2.0
license). Nothing is uploaded.

## How to make one

1. Workspace menu (top left, **DESIGN**) > **Render**. The ribbon shows one tab, RENDER.
2. Turn and zoom the 3D view until it shows what the picture should show.
3. **SETUP > Scene Settings**: the light, the background, the floor, the camera. A small picture in the dialog shows
   each change after a moment. OK keeps the settings in the design (one Undo takes them back).
4. **RENDER > Render**: size, quality and file, then OK. A bar moves; **Stop** gives up and leaves no file. The
   finished picture opens in a window of its own.

The colors and materials are the ones of **Appearance** (it is on the RENDER tab too): paint, plastic, chrome, brushed
metal, glass and wood look like what they are. What is hidden in the browser is not in the picture.

An AI app does the same with its tools `scene_settings` and `render_picture`.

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

| Setting | What it does |
|---|---|
| Environment | The light: Studio Softboxes (good for nearly everything), Even White, Light Tubes, Dark Studio, Sunny Day (hard shadows), Cloudy Day (soft ones), Evening Sun. All of them are computed by Fission 180, none is a photo |
| Rotation | Turns the light around the design |
| Brightness | 100 % is normal: white paper looks white |
| Background, Color | One color, or the environment itself |
| Ground Plane | A floor under the lowest point of the design, that shows its shadow |
| Reflections | The floor is polished |
| Camera | As the 3D view, or always orthographic, or perspective with a Focal Length (short: wide angle; long: flat and calm) |
| Exposure | +1 makes the picture twice as bright |
| Aspect Ratio | The picture's shape, 16:9 for example |

## How long it takes

It depends on the computer's processor (the graphics card is not used), the size and the quality. Worked out from what
was measured (0.3 million light paths per second for each processor core, with the floor):

| Picture | 4 cores | 8 cores |
|---|---|---|
| Draft, 640 x 480 | 12 seconds | 6 seconds |
| Standard, 1280 x 720 | 2 minutes | 1 minute |
| Final, 1920 x 1080 | 18 minutes | 9 minutes |

The floor's shadow makes it about three times slower: turn **Ground Plane** off when you do not need it. Smooth, dull
surfaces are done sooner than the table says, glass takes longest. You can work on in another design meanwhile.

## If the commands are greyed

The renderer is a program of its own in the folder `fission180-renderer`. A build of Fission 180 made before the
renderer was added does not have it; then **Render** and **Scene Settings** are greyed and their tooltips say why. The
same on a Quest headset or an Android phone: there is no renderer for them, open the design on a PC.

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

- Render on the graphics card; render inside the 3D view (the small picture in Scene Settings is there instead).
- Use your own environment photo, blur what is far away (depth of field), or place lamps. (A body with an LED
  appearance does glow and lights what is near it.)
- A pattern (wood, carbon...) is a color on the surface, not a relief. (Decals are in the picture, as they are laid.)
- More than 6 million triangles (12 million for all configurations together): hide some bodies or reduce the mesh
  bodies, or render fewer configurations at a time; it says so.

How it works inside: [dev/briefs/track-f.md](dev/briefs/track-f.md). What the renderer is made of, and the licenses:
[third-party.md](third-party.md).
