# Design: a thread of its own shows every VR picture (not built)

Written 2026-12-29, after the picture was kept moving while Fission computes
([fission180xr-android.md](fission180xr-android.md), section 11: "the keeper"). To be built only after that has
been tried on Luca's headset. Nothing here is in the program yet.

## In plain words

Today Fission's own thread draws each picture and hands it to the headset; the second thread steps in only
when Fission stays away. So a picture that takes long to draw is still felt: on a big design the room moves in
steps. The idea: the second thread shows **every** picture, at the headset's own rate, always. Fission
draws its pictures aside, as fast as it can, and the thread shows the newest finished one from where the head
really is. The room then follows the head smoothly however long Fission's drawing takes.

## What it would win (measured on a big design, PC, processor time, both eyes)

| | |
|-|-|
| Fission's Python in one frame | 5 ms |
| Coin's drawing in one frame, as it was | 20.8 ms |
| the same with each joint's origin kept as one list (`origin_marker.py`) | 6.0 ms |

Coin's times are without the graphics driver (the calls that draw are thrown away): the sandbox has no
graphics card, so with the driver the same frame takes 64 ms, most of it work that a headset's graphics chip
does beside the processor. An earlier version of this page gave those 64 ms as Coin's own; that was wrong.

So the origins' lists take most of what this design was to hide, and what is left to win on an ordinary
frame is about 11 ms on this PC (more on the headset: its processor is slower, by how much is not known).
What stays is the case nothing else helps: the first drawing after a big change, when all lists are made
anew (238 ms here, the driver included), and any design too big for the frame. **Try the headset with the
origins' lists first**; if its picture is then steady on a big design, this need not be built.

## Who owns what

| | Fission's thread (GUI) | The display thread |
|-|-|-|
| OpenXR: frame loop, swapchains, events | never | always |
| Head and controllers for Python | asks for the newest answer | locates them, once a frame |
| OpenGL context | its own, draws with Coin (on the Quest through gl4es) | its own, plain OpenGL ES 3 |
| Pictures | three sets of its own: colour and depth for each eye | reads the newest finished set |

Three sets: one being shown, one finished and waiting, one being drawn. Handing over is one index under a
lock; nobody waits for the other.

- **Contexts.** Two contexts that share their objects. OpenXR gets the display thread's. On the Quest gl4es
  keeps one picture of OpenGL's state for the whole process, so it stays with Fission's thread alone; the
  display thread calls the real library only, as the keeper does now.
- **Fence.** After its last draw Fission's thread makes a fence (`glFenceSync`) and flushes. The display
  thread takes a set only when its fence is signalled (`glClientWaitSync` with no waiting), else it goes on
  with the one before. It never waits on Fission's drawing.
- **Drawing.** `xr_still.cpp` as it is: colour and depth as a surface in the room. It would read Fission's set
  directly; the copies made at a take-over today are not needed.
- **Calls from Python.** `wait()` no longer waits for the headset but for a free set and a new pose; `render()`
  draws and hands over. Buzz, background, passthrough and events become small messages (as `Turn::Word`).
- **Turned off** (the switch on the VR page) it is all as in 0.1.0-beta.7.1.

## What it costs

- One picture more delay for what moves in the room by itself: controllers, laser and a gripped part come
  with Fission's rate, one step later, while the room around them moves smoothly. To soften it, the
  controllers could be drawn by the display thread later (a second step, not needed first).
- The graphics chip draws the warped surface in every frame, not only while Fission computes: estimated
  0.5 to 1 ms for both eyes on the Quest 3.
- Memory at 1680 x 1760: three sets of 47 MB in place of the 24 + 40 MB of today.
- Each small error of the warp (edges, see-through parts, reflections) would show all the time, not only while
  Fission computes. When Fission is in time (a picture not older than one frame), the picture should be
  copied as it is, not warped.

## What only a headset can answer

1. Does the Quest's graphics chip let the display thread's small drawing in between while Fission's big one
   runs? `EGL_IMG_context_priority` (high for the display thread) asks for it. If it does not, the
   thread waits for the chip and nothing is won when the chip is the slow part. Processor time is what is
   slow today, so it should win even then.
2. Does the headset's own correction (it turns the last picture with the head) already make this good
   enough? Compare 7.1 with the switch off and on, on a big design.
3. Do controllers that step while the room is smooth feel right?
4. Is the warp good enough to look at all the time?

## Order

1. Fission's frames made faster (fewer drawing calls): it helps the laser, the controllers and the desktop too.
   The joints' origins come first; then look at the headset again.
2. Questions 1 and 2 with a small test program on the headset, before the module is changed.
3. The module, behind the switch, off at first; `tests/keeper_check.cpp` made to run it all the time.
