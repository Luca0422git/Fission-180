# AI connector: Manufacture and Simulation (ai-cam-sim)

Branch `parity/ai-sheet-plastic`. The method: be the AI app, with the real MCP server, knowing only
what the connector says. Six jobs: a bracket milled from two sides, a turned shaft, an engraved
plate with tabs, a shelf bracket under load, a clip with contact, a heat sink.

## Next

- [x] First run of the six jobs
- [ ] A Face toolpath goes down beside the stock, not into it
- [ ] cam_operation / cam_edit / cam_generate / cam_post say when a toolpath cuts into the part
- [ ] False alarms: a tap in its own hole, a drill going out through the bottom of the stock
- [ ] Tools described in a call get their own number; a few sizes over the tool there is
- [ ] break_through that does nothing is said or done; valid JSON; deep single passes are said
- [ ] Simulation: a peak at the edge of a support is said, with the highest stress away from it
- [ ] Simulation: no "nothing pushes on it" with a prescribed movement
- [ ] plan_approach: turning and temperature questions say first what is not there
- [ ] Pocket with open ends leaves stock at the ends
- [ ] Checks, the jobs again, before / after table

## Found in the first run

| What | Result reported as fine? |
|---|---|
| Face: the cutter goes straight down into the stock at its edge | yes |
| Engrave below the floor it was picked on: 547 mm2 cut into the part | yes, only cam_simulate told; cam_post said "no problem" |
| break_through ignored for a tap | yes |
| emboss of a sketch with a text left the text out | yes (fixed) |
| Safety factor 0.55 taken from the sharp edge of the support | no warning; by hand about 1.18 |
| Heat sink: temperature asked, no word that there is no thermal study | yes |
| Tap reported as a gouge; drill through the stock reported as a crash | no: false alarms |
| Two described tools both number 1: the program is refused | no |
