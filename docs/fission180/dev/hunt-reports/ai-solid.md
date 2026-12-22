# Report: ai-solid (branch parity/ai-solid)

## Next

- [x] Eight parts made, rebuilt and changed through the real MCP server on the code as it was ("before").
- [ ] Fix, each with a check in `Fission180Tests/headless/ai_solid_check.py`:
  1. edit_step on a hole: size "M5" ignored, stays M6, says "Done".
  2. start_rebuild on a mesh: use convert_mesh's true round faces (118 invented chamfers, 114 s, no plan).
  3. rectangular_pattern: say how far apart the copies are, and when they overlap.
  4. on_faces and not_on_faces in one selector.
  5. compare_to_reference: a missing chamfer called "round, radius 13"; identical shape never "done".
  6. render / query_geometry cannot look at the reference while it is hidden.
  7. plan_approach: "make this from the drawing / photo" plans a drawing / a repair.
  8. a cut of a fixed length that no longer goes through after an edit: not said.
  9. sketch_dimension moves other curves and does not say so.
- [ ] Run the eight again, before / after table.
