<!-- A copy of docs/fission180/parity/form-solid.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Form: the surface, the solid and the timeline's step

How Fusion does it, and what Fission 180 does. The help pages and forum answers were read as search results
(2026-12-22), not page by page. **Guess** marks what no source confirmed.

| Fusion | Source | Fission 180 |
|---|---|---|
| Finish Form turns the T-Spline body into an ordinary solid (closed) or surface (open) | brief | `form_brep.shape`: a solid, or a shell |
| The converted body is split into separate surfaces at each star point | forum, conversion of forms [1] | patches end at star points; elsewhere a patch is as large as a rectangle of the cage allows |
| Flat parts become planes a sketch can lie on | Guess | yes: a flat piece of any outline is one true plane |
| Insert Edge, Exact: the shape stays, more faces are added where it takes them | help, Insert Edge [2] | `form_subdiv.insert`: exact to 1e-11 mm; the line ends in T points where it may, else it goes on |
| Insert Edge, Simple: no other point moves, the shape may change | help, Insert Edge [2] | the MODIFY tools' own (form_modify_lines) |
| Exact at 0.50 makes the fewest faces | help, Insert Edge [2] | the same |
| A form that crosses itself cannot be finished; Repair Body shows where | forum [3] | it IS finished and kept, so that no work is lost, but never as a broken solid: it is a surface body, a sentence and the timeline say so (`form_check`), and it is a solid again when the faces are pulled apart. The same for a form that touches itself (a wall of no thickness) |
| Shell on a finished form | Guess: as on any solid, refused where the form bends more tightly than the wall is thick | the same, first with OpenCASCADE's offset; where that gives up (a crease that runs out into a smooth face, many smooth faces at one point) `form_shell` makes the wall from the cage: a second form under the first (`form_inner`), within a hundredth of the wall's thickness, two at worst |
| One Form entry in the timeline for all bodies of a visit | brief | the first body's step leads, the others follow it |

1. https://help.autodesk.com/view/fusion360/ENU/index.html?guid=FRM-UTILITIES and the threads found with it
2. https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-54E0CE6E-3B42-4138-AA61-D52E4FF1D116.htm
3. https://forums.autodesk.com/t5/fusion-support/can-t-finish-form-because-of-t-spline-surface-self-intersects/m-p/13159643

## The methods, all published

Catmull and Clark 1978 (the surface); Stam 1998 (its rings round star points); Ramshaw 1987 (poles by blossoming);
Boehm 1980 (knot insertion); Sederberg and others 1998 (uneven knots) and 2003 (what a T point means). Not used: the
T-spline patents' own local refinement. Peters' and Loop and Schaefer's patches were read and left out: both leave
the surface by about a hundredth of a face; the way chosen follows it exactly but near star points, where up to 0.02
mm on a 20 mm body, within a quarter of a face, buys the smoothness (`form_patches.py`'s first comment).

The inside of a wall (`form_inner`) is a cage of the same make whose points on the surface lie at the wall's depth;
the cage follows from them by conjugate gradients (Hestenes and Stiefel 1952). No fitting code of others was read.
