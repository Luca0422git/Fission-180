<!-- A copy of docs/fission180/dev/kernel-time-limit.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# A time limit and a Cancel for the geometry kernel (planned, after 7.1)

**Why.** Some calls into OpenCASCADE do not come back, or only after minutes, and nothing about the part
tells it beforehand. Counted on made-up parts: about 150 of some 30,000 fillets, chamfers, drafts, offsets
and thickened faces still ran after 5 s of processor time, one draft after 170 s. Fission stands still
until somebody ends it, and what was not saved is lost. In 7.1 the dialogs try such a call in a second
program first, which can simply be ended. The Quest cannot start a second program.

**To be found out first.** Which of the calls that hang end by themselves when they are asked to?
OpenCASCADE has a way for that, `Message_ProgressRange`: the caller gives one to `Build()`, and an
algorithm that looks at it stops cleanly, on every system, with nothing left out. From the headers of
7.8.1:

| Call | Looks at the range |
|---|---|
| Booleans (`BOPAlgo_*`), offset and thicken (`BRepOffset_MakeOffset`), sewing, meshing | yes |
| Fillet and chamfer (`ChFi3d_*`), draft (`Draft_Modification`) | no: `Build()` takes one, the algorithm behind it has no place for it |

To do: run the list of hanging calls with a range that says stop after 2 s, and count which of them end, and
how long after. (An algorithm looks at the range between its parts only: one intersection that never ends is
not ended by it.) If that covers most of them, build this: a range in `kernelCall()`
(`src/Mod/Part/App/KernelGuard.h`), a limit in seconds, and a function that says stop, called from another
thread by a Cancel button.

**For the rest: out through the guard.** Core patch 61 has the way out of a call that crashed: the step
fails, the program goes on. A time limit can use the same one.

- *Linux and the Quest*: another thread waits for the limit and sends the computing thread a signal. The
  handler does what it does after a crash: it walks the stack back to the guarded call, and jumps only when
  every function on the way belongs to OpenCASCADE, so never out of the middle of `malloc`, Python or Qt.
  If not, it returns, and the signal is sent again a millisecond later.
- *Windows*: the thread would have to be stopped from outside and get the processor's single-step flag; the
  exception then comes from a normal place in the code and goes the way a crash goes there (`/EHa`). It
  cannot be tried in the sandbox, and a virus scanner may take one thread changing another for an attack.
  There the second program is the better way.
- What it costs, compared with a call that ends itself: a lock that OpenCASCADE holds at that moment stays
  locked, a value it was about to set for the first time is never set, and the memory of the call is lost.
  The shapes that went in may be changed half way, so it computes with a copy. For a program that had to be
  ended before, that is still a gain.

**For Python:** a limit in seconds for the calls that follow (0, as today: none), and one function that ends
the running call from another thread. The error says "took too long", not "crashed". Only calls that are in
a `kernelCall()` can be ended.
