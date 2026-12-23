# Track F: pictures that look like photos (the RENDER workspace)

Branch `track/f-render`. Nothing of it is on `develop`. For Luca, to decide whether it goes in.

**In one sentence:** in WORKSPACES > Render you choose a light, click Render, and Fission 180 makes a
photo-like picture of the design on your own computer, with the renderer Cycles (the one Blender uses, made by the same people; free, Apache-2.0).

**The one thing to know first:** the renderer is a program of its own (about 110 MB on Windows, a 70 MB download), and
no build of Fission 180 has it yet. Until the next full build, the two commands are grey and say why. You
can add it by hand in two minutes (below).

## Look at it in five minutes

1. Ask Claude for a **quick update of the branch `track/f-render`** and install it, as always (this branch has made none
   by itself: its commits do not start the big test run).
2. Get the renderer once: on GitHub **Actions** > **Fission 180 renderer** > the newest green run of `track/f-render` >
   **Artifacts** > `fission180-renderer-windows-x64`. Unzip it so that this file exists:
   `%APPDATA%\Fission180\Fission180\fission180-renderer\cycles.exe` (paste `%APPDATA%\Fission180\Fission180` into the Explorer's address
   bar, make the folder `fission180-renderer`, unzip into it).
3. Open a design. Workspace button (top left, **DESIGN**) > **Render**.
4. **SETUP > Scene Settings**: pick *Sunny Day*, turn *Rotation*; the small picture follows. **OK**.
5. **RENDER > Render**: Quality *Draft*, **OK**. The picture opens in a window. Try **Stop** too.
6. Give a body another look with **Appearance** (it is on this tab as well): *Chrome*, *Glass, clear*, *Oak*. Render again.
7. **FINISH RENDER** brings the design back.

## What works, and the proof

PROOF

## What does not

LEFT

## What is next

NEXT

## Decided without asking

DECIDED
