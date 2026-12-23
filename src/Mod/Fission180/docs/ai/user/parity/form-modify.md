<!-- A copy of docs/fission180/parity/form-modify.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Form > MODIFY

How Fusion's Form tools change a cage, and what Fission 180 does. Code: `form_modify.py` (all tools under
one name) and `form_modify_*.py`; the plan: `docs/fission180/dev/briefs/form.md`, part C.

**How far this is confirmed.** `help.autodesk.com` could not be opened from the session that wrote this (its
network settings do not allow the site). Everything marked **Help** was read as a web search's summary
of that page, not on the page itself. **Forum** / **Blog**: the same, for those sites. **Guess**: not
found; Fission's own choice. Names of options are Fusion's where the summary gave them.

Pages (all under `https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/`):
[overview](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/FRM-MODIFY-TOOLS.htm),
[Insert Edge](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-54E0CE6E-3B42-4138-AA61-D52E4FF1D116.htm),
[Subdivide](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-7B302860-4E06-436A-8680-B91EE1B4688C.htm),
[Insert Point](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-AE699581-D2DA-4491-B01D-125C7CC99CD7.htm),
[Merge Edge](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-F8325E94-884A-4642-9D1A-2AA6C9E8822A.htm),
[Bridge](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-E5C5927D-C0EB-42F7-A375-07F9C12F046C.htm),
[Fill Hole](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-C5BE69BB-BE8F-40D3-A593-A29509DE9BF8.htm),
[Erase and Fill](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-A0F9D28F-8F43-4590-B6CF-7E060D0A0CD3.htm),
[Weld Vertices](https://help.autodesk.com/view/fusion360/ENU/?guid=GUID-7D4E313C-DD4A-4D01-A1BC-066865B16DC2),
[Crease](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-B9D4880F-C1B5-4C20-AD18-6628D8C834A3.htm),
[Bevel Edge](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-D35C0331-D19A-401C-AFBE-E06C5C03B5CD.htm),
[Slide Edge](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-CBA643C9-9820-43B1-809D-4CC56B2A1431.htm),
[Smooth](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-FCB01B0E-828E-40A4-9ADB-DC3955267A53.htm),
[Cylindrify](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/FRM-CYLINDRIFY-CMD.htm),
[Flatten](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-5CD2E362-E9A5-4B0D-B856-2058D7926900.htm),
[Straighten](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/FRM-STRAIGHTEN-CMD.htm),
[Match](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-247EDEB1-2A51-4B9F-8F2C-E5E01BDCF301.htm),
[Interpolate](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/FRM-INTERPOLATE.htm),
[Thicken](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/GUID-3665FCD2-D2B2-4391-BC6E-F80B1DA2C8DD.htm),
[Freeze](https://help.autodesk.com/view/fusion360/ENU/?guid=FRM-REF-FREEZE-UNFREEZE).
Pull: [Alias SpeedForm's Pull dialog](https://knowledge.autodesk.com/support/alias-speedform/learn-explore/caas/CloudHelp/cloudhelp/2019/ENU/SpeedForm/files/GUID-900137CE-78D7-4725-89D6-D36775A221A1-htm.html)
(the same T-spline tools), and the forum thread "Pull function problem".

| Tool | What Fusion does | Source | Fission 180, where Fusion's is not known |
|---|---|---|---|
| Insert Edge | Picks edges. Location is a part of the way to the neighbouring edge, below 0 goes to the other side. Insertion Side Single / Both. Simple moves no point but the shape may change; Exact keeps the shape by adding and moving points | Help | Default 0.5. Lines that end inside the body end in T points. |
| Subdivide | Picks faces. Simple / Exact; four-cornered faces get a number along the length and the width, others a number a side | Help | 2 by 2. Other faces are cut from their middle, so their number a side is even |
| Insert Point | Click points on edges, one after another; Simple / Exact; may give triangles and many-sided faces | Help | Two points on one face are joined by an edge; at least two points |
| Merge Edge | Two groups of rim edges are joined, on one body or two; Maintain Crease Edges | Help | Group one comes to group two. As many edges, or a multiple (the rest are T points) |
| Bridge | Two sets of faces or edges; Follow Curve; Twists (whole turns); Faces between; flip for each side; numbers of edges equal or a multiple; Maintain Crease Edges | Help | Starts where the two loops lie nearest; "shift" turns the pairing. Two faces that look the same way: with 3 faces or more the bridge bends out and back like a handle, with fewer it is flat and the dialog says so (Guess: Fusion's help does not say) |
| Fill Hole | One rim edge of the hole. Reduced Star: fewest star points. Fill Star: one face. Collapse: to a point in the middle, Weld Center Vertices | Help | Collapse adds faces from the rim to the middle, the rim stays (as in Fusion's pail tutorial); not welded: a ring of faces whose inner points lie on one place |
| Erase and Fill | Faces go, the hole is filled as Fill Hole does | Help | |
| Weld Vertices | Vertex to Vertex: the first goes to the second. Vertex to Midpoint. Weld to Tolerance: many points, those within the tolerance meet at their average | Help | |
| UnWeld Edges | Opens the body along the edges; can make two bodies | Help | One edge inside a body cannot open by itself: said plainly |
| Crease, UnCrease | Edges; points only at outside corners | Help | |
| Bevel Edge | The edge goes, two new ones at Bevel Location (a part of the way), Segments faces between them | Help | New edges of a creased edge are creased (the flat keeps its sharp sides) |
| Slide Edge | -1 to 1; 0.5 is half way to the neighbour; works best on loops | Help | |
| Smooth | Faces and a rate | Help | Rate 0 to 1: how far each point goes to the average round it. Rims and creases are smoothed along themselves |
| Cylindrify | Faces of a strut or hole made round; Auto Feature Selection | Help | Best cylinder through the surface there; Auto takes the whole ring of faces |
| Pull | Vertices to the nearest place on a body: Auto or Select Targets; Control Points or Surface Points | Forum, Help for SpeedForm | Auto: any body in sight |
| Flatten | Fit (at least 4 points), Select Plane (1), Select Parallel Plane (2: a parallel plane through their average); Control Points / Surface Points | Help | |
| Straighten | Fit (3), Select Line (1), Select Parallel Line (2), Select Two Points (1); Control Points / Surface Points | Help | |
| Match | Rim edges to sketch curves or body edges. Connected (G0); Tangent (G1), Curvature (G2) only to a face of a body; Tangency Weight, Alternate Tangent, Spacing Uniform | Help | |
| Interpolate | A body. Control Points: the surface goes through where the control points are. Surface Points: the other way | Help (short) | Surface Points: the control points move onto the surface (Guess) |
| Thicken | A body. Sharp: joined by a straight face. Soft: by a rounded one. No Edge: not joined. Normal at each control point, or Axis. A closed body gets a second, separate surface. Not an exact shell | Help | |
| Freeze, UnFreeze | Faces or edges other edits do not change; the edges next to them are locked too | Help | Also freezes the points of the faces round them, as the surface there depends on those |
| Delete | Vertices, edges, faces | Help | Faces leave a hole. An edge joins its two faces; points left in the middle of a line go with it, else they stay as T points |

## What a smooth cage cannot do

- **Exact.** A line of the cage may stand at an uneven distance (`form_knots`, `Cage.knots`), so Exact keeps the
  surface to the last digit: Insert Edge, Insert Point straight across faces, Subdivide on some faces or all. It adds
  the points it needs beside the new line. Thirds round star points and lines from corner to corner have no exact
  answer: the dialog then says by how many millimetres the surface moved.
- **G2.** Across a rim this surface always has curvature 0, so Curvature (G2) can only be reached against a
  face that is flat across its edge. Match says so rather than pretending.
