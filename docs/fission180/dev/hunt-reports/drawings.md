# Hunt report: drawings (2026-12-21), handed over unfinished

Branch `hunt/drawings`. The parent session stopped this hunter early and handed the area to a new
session, so **nothing is fixed yet**: below are the bugs seen, how to reproduce them, what was
found about their cause, and the planned fix. No test suites were run (no code changed).

## Bugs found (not fixed)

### 1. Deleting a hole that has a dimension on the drawing leaves a broken dimension
- Reproduce (headless, `drawing_fixtures.plate`): base view Top at 1:1; a Diameter dimension on
  the hole at (60, 35) (the circle with centre x > 0 in `drawing_annot.elements`); then
  `delete.delete_steps(doc, [doc.getObject("Hole2")])`, recompute, `drawing.refresh(page)`.
- Seen: the dimension stays on its old view element name, which is now a line. TechDraw prints
  `Dimension 2d reference is a Line` on **every recompute**, the dimension stays
  `['Touched', 'Invalid']` for good (the design always looks changed) and still reads ⌀10.
- Cause: `drawing_track.wanted()` finds the source by its element name on the body ("Edge7");
  after the delete that name is a line, so `_follow` keeps the old reference.
- Fusion keeps such "disassociated" dimensions and warns; it does not delete them.
- Planned fix (`drawing_track.follow_dimension` / `follow_page`): when the source is gone and the
  reference no longer is of the kind it was made on, **park** the dimension: keep its old
  references and sources in a property (for example `Fission180LostRefs`), set
  `References2D = []` (tested: TechDraw then computes it with no error, `Up-to-date`), hide it,
  and log one `[Fission 180]` warning. On every later follow, try to re-attach a parked
  dimension (so Undo of the delete brings it back: follow runs in a timer outside the undo
  transaction, so deleting the dimension there could never be undone).

### 2. A centre mark on a deleted hole jumps onto another hole
- Reproduce: as above, plus `drawing.add_center_mark(top, <the hole at (60, 35)>)`; delete Hole2.
- Seen: `drawing.center_marks(top)` moves from centre (20, 10) to (-20, -10): the other hole now
  has a centre mark nobody put there.
- Cause: `drawing.follow_center_marks` moves a mark whose circle is gone to the nearest circle of
  the same size (meant for a moved hole). Planned fix: record the mark's 3D source
  (`drawing_track.source_of(view, name)`) when it is made and follow that; a mark whose source is
  gone is parked like the dimension (not moved); for marks from older files keep the nearest-circle
  rule but never onto a circle that already has a mark.

### 3. Centreline: clicking the same edge twice (or two edges on one line) makes a centreline on the edge
- Reproduce: `drawing.add_centerline(view, "Edge0", "Edge0")` is accepted. In the GUI
  (`drawing_ui.CenterlinePanel.on_press`) a second click on the first edge is passed straight
  on. Planned fix: refuse the same edge and two collinear edges (distance between the lines
  ~0) with a plain reason, as for non-parallel edges.

## Useful findings for the next hunter
- FreeCAD 1.1's stable element names help: `shape.getElementMappedName("Edge7")` returns a
  **string**; `shape.getElementName(that_string)` gives the element's current "EdgeN" or `''`.
  On the plate it follows a hole across a fillet edit, a moved hole, a taller part and the
  delete of the *other* hole (renumbered Edge7 -> Edge6), and returns `''` for a deleted hole.
  But it also returns `''` for every edge once a feature is added after (a boss) or inserted
  earlier: `''` is not proof that the element is gone; a resolved name is trustworthy.
- Possible related bug (not checked): with element-name tracking, a dimension may jump to
  another circle after a boss is added later in the timeline (names renumber). Worth a check.
- Headless only: a detail view made and the model changed right after crashes FreeCAD in
  TechDraw's second detail cut thread (known, lessons.md): call
  `drawing.wait_for_detail_cuts()` before changing the model in a headless check.
- API edges accepted without complaint (the dialogs prevent them, low priority): a dimension on
  an element that does not exist ("Edge999", then "2D references are corrupt"), a Distance on
  the same edge twice (reads 0), a text note of size 0 or negative.
- The probe used: a headless script making the plate, a Top view, dimensions, a centre mark and
  a balloon, then deleting Hole2 and printing `dimension_text`, `References2D`, `State` and
  `center_marks` before and after.

## CHANGELOG lines (once fixed)
- Deleting a hole that had a dimension on a drawing no longer leaves a broken dimension that
  reports an error on every update; it is hidden and comes back on Undo.
- A centre mark no longer moves onto a different hole when its own hole is deleted.
- A centreline needs two different edges side by side; clicking one edge twice no longer
  draws a centreline on top of it.
