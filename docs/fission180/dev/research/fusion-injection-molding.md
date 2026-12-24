# Fusion INJECTION MOLDING simulation, and a fill estimate we can write ourselves

Black-box documentation research, done 2026-12-23, for outline §7.18 (Injection Molding study). Same rules as `fusion-simulation.md`: copy the behaviour, never Autodesk's wording, icons or code. No GPL code was read for this file, and none may be used.

**Source tags.** **A[n]** Autodesk Fusion help and Autodesk University. **M[n]** Autodesk help for Moldflow or Inventor (other products: a hint, not a Fusion fact). **P[n]** paper or book. **D[n]** supplier data sheet. **T[n]** other web page. **C** computed here in Python. **G** my guess or a recommended Fission 180 choice; **G (mem)** textbook knowledge not looked up in this session.

**Research limits.** Pages could not be opened from here (blocked hosts), so every A/M/P/D/T fact comes from a search excerpt (about 100 searches), not from the page itself. Nobody looked at Fusion's window. Before a number from section C ships, open its source once.

## Summary

- Fusion's study is **ready to solve when it is created**: material, injection location and process settings have defaults; only a target body may be missing. A **Setup Summary** dialog opens by itself and doubles as the pre-check (A[1] A[2]).
- **Process Settings** holds four things: Injection Time (Automatic or Specified), Melt Temperature, Mold Surface Temperature, Shrinkage Allowance (A[5] A[6]). No pressure or clamp limit was found.
- Results have two layers: **Guided Results** (three questions: fill? visual defects? warp?) and **standard results** in the browser (A[8] A[9]).
- **Recommended method:** Hele-Shaw flow on a solid grid with the local wall thickness (B.2), a frozen-layer and bulk-temperature correction along the flow, and a 1D sweep for the Automatic time.
- **Do not build** warpage or packing. Grey them with the reason: they need shrinkage (pvT) data and a packing solve that a fill estimate does not have.
- **Material data is the bottleneck.** Usable published viscosity over a temperature range: ABS, PS, PP, HDPE, LDPE. PA66 and PC: one temperature only. PA6, POM, PMMA, PC/ABS, TPU, PA66-GF30: none found that can be used.

---

## A. How Fusion's study works

### A.1 Setup

| Command or dialog | Behaviour | Source |
|---|---|---|
| New Study > Injection Molding Simulation | Named "Study 1 - Injection Molding Simulation" in the tutorial. Set up automatically with defaults. 6 tokens a solve, or the Simulation Extension. | A[1] A[3] A[16] |
| **Setup Summary** | Opens by itself on creation; later under Setup tab > SOLVE > Setup Summary. Rows: Target Body, Material, Injection Locations, Injection Time, Melt Temperature, Mold Surface Temperature, Aesthetic Faces. Each row opens its editor. | A[1] A[2] A[4] |
| Target Body | Picked on the canvas. **One body per study**; other bodies need another study. | A[3] |
| Materials > **Study Materials** | Searchable database of more than 10,000 grades. Browser of favourites, recent and current-study materials; "set as default material"; a Recommended Processing section with the temperature ranges. | A[7] |
| Default material | Not found. | unknown |
| Boundary Conditions > **Injection Locations** | Click points on the part; add and delete from the dialog; visibility toggle. An existing location is a **circle glyph that is dragged** to move it (or marking menu > Edit Injection Location). | A[10] A[13] |
| Default injection location | One exists on creation (A[1]). An AU 2022 handout says it is put at the part's **centroid** (A[15]); the tutorial's default is on an unsuitable side and must be moved (A[12]). | A[15], old |
| "Suggest location" | **No such command found in Fusion.** The Suggest tab belongs to Inventor Tooling (minimum flow resistance), M[1]. | M[1] |
| Gate diameter | No such field found. | unknown |
| Advice in the help | Shortest flow distance, into a thick section, balanced filling, more locations for large parts, not on a visible face. | A[11] A[15] |
| **Process Settings** (Setup tab) | See A.2. | A[5] A[6] |
| **Aesthetic Faces** | Faces that must look good. Visual-defect results can then be filtered to them, and a gate on one gives a warning. The command's place in the toolbar was not found. | A[2] A[9] |
| Mesh settings | None found for this study; the solve meshes by itself ("several minutes"). | A[4] |
| Scope | Part only: no runners, cooling channels or mold. | A[1] |

### A.2 Process Settings dialog

| Field | Choices | Default | Source |
|---|---|---|---|
| Injection Time | **Automatic**: the solver finds the time with the **lowest injection pressure**. **Specified**: typed. | Automatic (G) | A[5] A[6] |
| Melt Temperature | Temperature of the plastic entering the mold. Stay in the material's range, near its middle. | from the material | A[5] A[6] |
| Mold Surface Temperature | Temperature at the mold/part interface. | from the material | A[5] A[6] |
| Shrinkage Allowance | Used for warpage (G). | not found | A[6] |
| Reset to default | Arrow icon. | | A[5] |
| Packing | Automatic, not editable. | | A[6] |
| Max pressure, clamp force | **Not in the dialog, as far as found.** The help speaks of a "default machine" whose half capacity is 90 MPa, so 180 MPa. Moldflow's default is also 180 MPa. | 180 MPa | A[14] M[2] |

### A.3 Pre-check (icons in the Setup Summary; clicking one shows what to improve, A[2])

- **Red error, cannot solve:** target body missing (A[2] A[4]).
- **Yellow warning, can solve:** injection location on an aesthetic face; melt temperature outside the material's range (A[2] A[13]).

### A.4 Results

**Guided Results** (panel with three tabs; upper half = verdict, lower half = **Next Steps** with buttons that lead back to the right setup dialog) (A[8] A[12] A[17]):

| Tab | Question | Verdict | Source |
|---|---|---|---|
| Fill | Will my part fill? | From Fill confidence. Four outcomes: easy to fill; difficult, or may have quality problems; unlikely to fill, or will have quality problems; will not fill. | A[18] |
| Visual defects | Will my part have visual defects? | How likely weld lines and sink marks are, for all faces or aesthetic faces only. **Surface Finish** previews texture and gloss; it changes nothing on the part. | A[9] |
| Warpage | Will my part warp? | How much of the part is over the tolerance. Default tolerance: **86 % of the maximum warpage**; changed with the legend slider. | A[19] A[20] |

**Standard results** (Results browser, groups **Fill + Pack** and **Warp**; they open as they become ready) (A[21] A[22]):

| Result | Meaning, and limits given by the help | Source |
|---|---|---|
| Fill animation | Front over time, played with the bar under the canvas. | A[12] A[21] |
| Fill confidence | Gray = short shot; yellow, orange, red = harder. Temperature too low at the front is one cause. | A[18] |
| Injection pressure | Highest pressure before the machine switches to pressure control. **At most 50 % of the machine (90 MPa).** | A[14] |
| Quality prediction | From pressure, temperature and other results. | A[23] |
| Avg. temperature (end of fill) | Through the thickness. Front temperature should vary 2-5 °C at most. | A[21] A[23] |
| Solidified plastic (end of fill) | Frozen share of the wall. **Under 25 %.** | A[24] |
| Time to ejection temperature | Should be even over the part. | A[21] |
| Air traps; Weld lines (coloured by meeting angle) | Compare with the animation. | A[21] A[25] |
| Sink marks depth | Tutorial tolerance **0.05 mm**. | A[12] A[21] |
| Grow from | Which location fed which region (several gates). Seen in one Fusion excerpt, otherwise Moldflow. | A[1] |
| Warpage tolerance; Deflection (all effects) | Deflection against a best-fit plane. | A[19] A[20] |

Thresholds behind Fusion's fill colours: **unknown**. Moldflow's: yellow above 80 % of the pressure limit, red at 100 %, and a low-temperature limit of unknown size (M[3]). Moldflow separates weld line and meld line at a meeting angle of **135°** (M[4]).

### A.5 The tutorial, step by step (A[3] A[4] A[12] A[13] A[26])

1. Sample part (a handle) > Simulation > New Study: Injection Molding Simulation. In the Setup Summary pick the target body, check material and temperatures, read the yellow warning. Solve.
2. Guided Results: Fill (verdict, Fill animation, Injection pressure), Visual defects (sink depth against 0.05 mm), Warpage. Read all Next Steps and choose the two changes that help most.
3. Clone the study, rename it "Move inj loc", drag the location to the middle of the handle's base, solve. Then clone the simulation model too, change the thickness of the problem rib, solve.
4. Compare tool: fill confidence, pressure, sink depth, warpage tolerance side by side.

---

## B. The fill estimate

### B.1 Physics (thin walls, creeping flow, no slip, no melt compression)

Notation: h wall thickness, b = h/2, z from the mid-plane, η viscosity, G = |∇p|, Q flow rate, τw wall shear stress, γw true wall shear rate, α = k/(ρ·cp).

| Item | Formula | Source |
|---|---|---|
| Generalised Hele-Shaw flow | ∇·(S ∇p) = 0 in the plane, **S = ∫₀ᵇ z²/η dz**, mean velocity u = −(S/b)∇p. At the front p = 0, at the walls ∂p/∂n = 0. | P[1]; integral form seen in P[2] |
| Wall stress | τw = G·b; at depth z: τ = G·z | G (mem) |
| Power law | η = K·γ^(n−1) | P[3] |
| Slot, power law | γw = 2(2n+1)/n · Q/(W h²); Δp = 2 K L γwⁿ / h | G (mem), checked C |
| Tube, power law | γw = (3n+1)/(4n) · 4Q/(πR³); Δp = 2 K L γwⁿ / R | G (mem), checked C |
| Disc from a centre gate | with g = (2n+1)/n · Q/(π h²): Δp = (2K/h) gⁿ (R^(1−n) − r₀^(1−n))/(1−n); r(t) = √(r₀² + Qt/(πh)) | G (mem), checked C |
| Cross-WLF | η = η₀/(1+(η₀γ/τ*)^(1−n)); η₀ = D1·exp(−A1(T−T*)/(A2+T−T*)); T* = D2 + D3·p; A2 = Ã2 + D3·p. T in kelvin. | M[5] P[4] |
| Any viscosity | At each z solve η(γ)·γ = G·z for γ, then integrate S. Tabulate u(G, h, T) once per material. | C |
| Frozen layer, early filling | δ = 2λ√(α t), erf λ = (Tf−Tw)/(Tm−Tw), t counted **locally** from the passing of the front; Tf = ejection or no-flow temperature | √t law P[5] P[6]; erf form G (mem) |
| Frozen layer, long flow | Fresh hot melt slows it: power 1/3 instead of 1/2 fits many polymers (Barrie) | P[7] |
| Heating by shear | ΔT ≈ Δp/(ρ·cp), about 5 °C per 10 MPa (PP) | G (mem), C |
| Bulk melt temperature | ρ·cp·u·h·dT/dx = G·u·h − 7.54·k·(T−Tw)/h (both walls, Nusselt number 7.54) | G (mem) |
| Cooling time of a plate | mid-plane reaches Te: t = h²/(π²α)·ln(4/π·(Tm−Tw)/(Te−Tw)); mean over the wall: 8/π² in place of 4/π | T[1], checked C |
| Clamp force | ∫p dA over the area seen along the opening direction. Upper bound: p_max·A. Rule of thumb: 3 tons/in² (2 to 10); stay under 80 % of the machine. | M[6] T[2] |

**Warning on the cooling formula.** A 2003 paper says many published versions contain errors (P[8]). The "Ballman and Shusman" version with **2π** in place of π² (G (mem)) gives **1.57 times** too long a time. Use the two formulas above; both were checked here against the exact series.

**Automatic injection time.** Sweep t from 0.05 to 30 s along the longest flow path with the frozen layer and bulk temperature, and take the lowest pressure. It needs both effects. With frozen layer alone the minimum sits at an unreal 12 s. With both (C; ABS 240/45 °C, 150 mm path, constant-viscosity slot formula at the apparent rate, so pressures about 16 % low):

- 1 mm wall: **0.32 s**, 86 MPa, front at 237 °C. 2 mm: **1.3 s**, 27 MPa, 215 °C. 3 mm: **2.8 s**, 13 MPa, 209 °C.

The curve is flat near its bottom (2 mm: 26.7 to 27.8 MPa from 1 to 2 s): show the time with two digits at most.

### B.2 On what mesh

| Option | How | Known errors |
|---|---|---|
| **1. Tetra nodes (recommended)** | Tetra mesh as for the stress studies; solve ∇·(m∇p) = 0 with m = u/G of a slot of the **local** thickness; linear elements, SciPy sparse. No mid-surface needed: a slab of any layer count gives the exact Hele-Shaw answer. | Not prototyped here, only option 2 was (G). Thickness error dominates (below). Flat, obtuse tetrahedra can give negative links between nodes: clip or check them, or the front runs wrong. |
| 2. Voxel grid | Same equation on cubes, very simple code. | Stair-stepped slanted walls; walls under 2 voxels break; a 1 mm wall in a 200 mm part needs millions of cells. Measured below. |
| 3. Path length only | Shortest path from the gate with speed ∝ h. | Exact for parallel legs (D.4); wrong where thickness changes along a path; no pressure. Good as a live preview and for ranking gate positions. |
| 4. Mid-surface shells | Classic 2.5D. | Needs a mid-surface from any solid: not available. |

**Front advance** (all options; flow analysis network, P[9]): full cells solve for p, cells next to them have p = 0, the flow into each fills it; the time is the filled volume divided by Q. Count time from **volume**, never by summing step lengths: a first version that clipped overfilled cells ended at 2.4 times the right time.

**Measured on a small voxel prototype** (C; power-law PP, known thickness; throwaway code, not in the repo):

| Case | Result against theory |
|---|---|
| Strip, 100 cells long | pressure 4.978 against 4.978 MPa; time exact |
| Quarter disc, 0.5 mm cells, gate radius 4 cells | arrival at r = 20 mm: mean +1.9 %, from −0.6 to +4.7 % around the ring (grid direction); pressure +0.21 MPa at every radius (+22 % at 10 mm, +10 % at 28 mm), all from the coarse gate |
| Two legs 3 and 2 mm | front ratio 1.51 against 1.5 |
| Two gates | weld in cell 49 (theory 49.5); flow 3:1, cell 74 (74.25) |
| Speed | 5,652 cells, 280 steps, up to 25 passes each: 39 s. Too slow as it is: fill several percent of the volume per step, start from the last solution, use conjugate gradients. |

**Thickness is the critical input.** Pressure goes with h^−(2n+1): at n = 0.38, h 10 % too large gives −15 %, 10 % too small +20 %.

- Largest inscribed ball: right in flat walls, too small near rims, too large where a rib meets a wall. `plastic_advice.py` (`inscribed`) already measures walls on the exact shape: reuse it.
- Distance field on voxels: right for an even number of layers, **one voxel too thick for odd** (3 read as 4), C.
- Solid round bar: with h = diameter the pressure is only 46 % of the truth (n = 0.38; 38 % Newton). With h = 2·volume/surface it is 121 % (150 % Newton): better for bosses and pins, C.

Limits of the Hele-Shaw idea itself: each region should be longer and wider than **4 times** its thickness, better 10 times (M[7]). It ignores fountain flow and cannot be trusted in blocky parts (P[5] P[10]). Say "too thick for this estimate" where that fails. Expect ±30 % on pressure at best (G), and state it.

### B.3 Defects from the front

| Defect | Rule for Fission 180 | Basis |
|---|---|---|
| Short shot | needed pressure over the machine limit, or 2δ ≥ h before the front arrives | M[3], G |
| Fill confidence | yellow over 80 %, red at 100 % of the limit, or when more than 25 % is frozen | M[3] A[24], G |
| Weld line | neighbouring nodes with about equal fill time whose fill directions meet: angle under 135°; over 135° meld line, shown fainter | M[4] |
| Air trap | node that fills later than all its neighbours (local maximum of fill time). Drop those on the mold's parting edge as "vented". | definition M[8]; rule G |
| Several gates | carry the gate's number along with the front ("Grow from"); weld candidates where numbers differ | A[1], G |
| Sink mark | **indicator, not a depth**: local ball thickness over nominal wall on the opposite side. Rib base over 50-60 % of the wall is the usual limit; a patent reports marks from 25 % (TPO) and 40 % (others). | T[3] P[11] |
| Shear | γw at the gate and τw in the part against section C's limits | T[4] |

---

## C. Materials

### C.1 Viscosity (Cross-WLF, D3 = 0 unless noted; last column is C: η at 1000 1/s, use as a unit test)

| Plastic | n | τ* Pa | D1 Pa·s | D2 K | A1 | A2 K | Source | η(1000) Pa·s |
|---|---|---|---|---|---|---|---|---|
| ABS | 0.289 | 3.48e4 | 8.62e11 | 373.15 | 24.96 | 51.6 (not seen, usual value) | P[12] | 177 at 240 °C |
| PS (Styron 615, 0.02 % aluminium flakes) | 0.372 | 21765.5 | 4.325e10 | 373.15 | 25.245 | 51.6 | P[13] | 80.4 at 220 °C |
| PP (PP505P) | 0.26 | 34523.77 | 5645.56 | 497.53 | 7.08 | 249.86 | P[14] | 122 at 230 °C |
| PP filled (Isofil H 40 C2 F) | 0.3162 | 12354.6 | 1.46e13 | 263.15 | 26.297 | 51.6 | D[1] | 86.1 at 228 °C |
| PP talc (Innopol CS 1-4140) | 0.3189 | 5574.59 | 1.10973e17 | 263.15 | 34.061 | 51.6 | P[15] | 115 at 230 °C |
| HDPE | 0.394 | 64570 | 3.76e15 | 153.15 | 33.21 | 51.6 (D3 = 0.15 K/MPa) | P[4]; a second set in P[16] gives 180 at the same point | 179 at 210 °C |
| LDPE | 0.366 | 55764 | 1.33e19 | 233.15 | 45.04 | 51.6 | P[16] | 142 at 200 °C |
| PA6-GF30 | 0.228 | 2.43e5 | 2.93e17 | 292.64 | 41.43 | 48.57 | page not identified: **trace first** | 108 at 280 °C |
| PA66-GF50 | 0.258 | 1.83e5 | 3.44e15 | 323.1 | 37.07 | 51.6 | page not identified: **trace first** | 94.6 at 290 °C |
| PA66-GF30 (Heramid A) | 0.2 | 5500 | 3.00e30 | 323.17 | 76.1 | not seen | P[17] | 17.5 at 290 °C with A2 = 51.6: **implausibly thin, do not use** |

Incomplete: PC Lexan OQ1028 (P[18]: seen only rounded, n = 0); PC in a C-MOLD log (T[5]: D1 4.5e10, D2 417.15, A1 25.9, A2 61.2; n and τ* not seen); PMMA Plexiglas V825 (P[19]: only n = 0.21, τ* = 1.48e5 Pa seen); POM Ultraform N2320 (P[20]: only n = 0.1507 seen). Opening these four pages would close most of the gap. **Nothing found:** unfilled PA6, unfilled PA66 (only the power law below), PC/ABS, TPU.

Power law from the International Plastics Handbook, table 3.11 (P[3]); one temperature only, K in Pa·sⁿ:

| Plastic | K | n | T °C | | Plastic | K | n | T °C |
|---|---|---|---|---|---|---|---|---|
| PP | 7.5e3 | 0.38 | 200 | | PS | 2.8e4 | 0.28 | 170 |
| HDPE | 2.0e4 | 0.41 | 180 | | PA66 | 6.0e2 | 0.66 | 290 |
| LDPE | 6.0e3 | 0.39 | 160 | | PC | 6.0e2 | 0.98 | 300 |

The PC row is nearly Newtonian, so it overstates viscosity at molding rates: it is good for low shear only.

### C.2 Processing and thermal data

Melt and mold ranges in °C. ρ kg/m³, k W/(m·K), cp J/(kg·K). Te = ejection temperature °C. "?" = unknown.

| Plastic | Melt | Mold | ρ melt | ρ solid | k melt | cp melt | Te | Sources |
|---|---|---|---|---|---|---|---|---|
| ABS (Terluran GP-22) | 220-260 | 30-60 | 927 | ? | 0.202 | 2570 | 91 | D[2] |
| PP | 200-280 | 20-80 | 784; 740 | 900 | 0.22 | 2667 | 108 (filled grade) | T[6] P[14] D[3] D[1] |
| PC (Makrolon 2807) | 280-320 | 80-120 | 1020 | 1200 | 0.214 | 2100 | 130 | D[4] D[5] T[6] |
| PC/ABS (Bayblend T65 XF) | 240-280 | ? | 945 at 260 °C | 1130 | 0.141 | ? | 120 | D[6] T[6] |
| PA6 (Ultramid B3S) | 250-270 | 60-100 | ? | 1130 | 0.33 (solid) | ? | 145 | D[7] T[6] |
| PA66 (Ultramid A3K) | 280-300 | 60-100 | ? | 1130 | 0.33 (solid) | ? | ? | D[8] T[6] |
| PA66-GF30 (Ultramid A3EG6) | 280-300 | 80-90 | ? | 1360 | ? | ? | 195 | D[9] |
| POM (Ultraform N2320) | 190-230 | 60-120 | ? | 1400-1410 | ? | ? | 110 | D[10] |
| HDPE | 180-280 | 20-60 | ? | 961 | ? | ? | 103.3 | T[6] P[16] T[7] |
| LDPE | 160-260 | 20-60 | ? | 911 | 0.31 | 3400 | 88.2 | T[6] P[16] P[21] |
| PS (Styrolution 158N) | 180-260 | 20-50 | 936 | ? | 0.155 | 2300 | 96 | D[11] T[8] |
| PMMA (Plexiglas 8N) | 220-250 | 40-90 | 1060 | ? | ? | 2440 | 90 | D[12] T[6] T[9] |
| TPU | 190-230 | 20-50 | ? | 1084-1240 | ? | ? | ? | T[6] D[13] |

Resulting α in mm²/s (C): ABS 0.0848, PC 0.0999 (the sheet itself says 0.1), PS 0.0720, PP 0.105.

### C.3 Limits and flow length

Shear stress limit (part) and shear rate limit (gate): Moldex3D's general table, T[4]. A trade magazine gives the same ABS, PC and PP values (T[10]). Users doubt how such limits are found (M[9]): use them as warnings.

| Plastic | MPa | 1/s | Flow length : wall, T[11] | same, T[12] |
|---|---|---|---|---|
| ABS | 0.30 | 50,000 | 200-250 | 30-50 (outlier) |
| PP | 0.25 | 100,000 | 250-350 | 200-300 |
| PC | 0.50 | 40,000 | 80-150 | 30-100 |
| PC/ABS | 0.40 | 40,000 | ? | ? |
| PA6, PA66 | 0.50 | 60,000 | 200-250 | 140-340 |
| POM | 0.45 | 40,000 | 200 | 100-200 |
| HDPE | 0.08 (low, check) | 40,000 | 250 | ? |
| LDPE | 0.08 (low, check) | 40,000 | 280 | ? |
| PS | 0.25 | 40,000 | 250 | 200-250 |
| PMMA | 0.40 | 40,000 | 150 | 130 |
| TPU | 0.40 | 20,000 | ? | ? |

---

## D. Validation problems (all C; closed forms from B.1)

PP power law K = 7500 Pa·sⁿ, n = 0.38 (200 °C), isothermal, no frozen layer, unless noted.

| # | Problem | Answer |
|---|---|---|
| 1a | **Strip** 100 × 50 × 2 mm, gate over the full edge, Q = 20 cm³/s | fill time 0.5000 s; γw 926.3 1/s; τw 0.1006 MPa; **Δp 10.06 MPa**; S 1.989e-12 m³/(Pa·s); clamp 25.14 kN (half of p_max·A) |
| 1b | Same strip, ABS Cross-WLF at 240 °C | η₀ 10,350 Pa·s; γw 1047 1/s; **Δp 17.98 MPa** |
| 1c | Newton check, η = 100 Pa·s, same strip | 6.000 MPa (12ηQL/(Wh³)) |
| 1d | 50 mm at 3 mm wall, then 50 mm at 2 mm, W = 50 | 2.463 + 5.028 = **7.491 MPa** |
| 1e | Strip as 1a at constant 10 MPa | full after 0.1397 s; front ∝ t^(n/(n+1)), so at half that time 82.62 mm |
| 2 | **Disc** R = 100, h = 2, gate radius 2 mm, Q = 20 cm³/s | full after **3.140 s**; Δp **5.651 MPa**. At 0.5 / 1 / 2 s: r = 39.94 / 56.45 / 79.81 mm, p = 2.961 / 3.801 / 4.842 MPa. Clamp 46.09 kN; p_max·A would say 177.5 kN |
| 3 | **Tube** R = 2, L = 50 mm, Q = 20 cm³/s | γw 4481 1/s; τw 0.1831 MPa; **Δp 9.153 MPa**. Newton, η = 100: 15.92 MPa |
| 4 | **Two legs** from one gate, each 100 × 20 mm, h = 3 and 2 mm, Q = 10 cm³/s | thick leg first, at **0.8667 s**; thin front then at **66.67 mm**; ratio **1.500 = h₁/h₂**; flows 6.923 and 3.077 cm³/s; pressure 4.663 MPa, jumps to 7.297, ends at 10.95 MPa at 1.000 s |
| 5 | **Two gates** at the ends of strip 1a, 10 cm³/s each | weld at **50.00 mm**, 0.5000 s, 3.864 MPa (one gate: 10.06). Unequal flows: weld at L·Q₁/(Q₁+Q₂) |
| 6 | **Cooling, 2 mm plate** | table below |

Problem 4's ratio holds at every moment, for **any** isothermal viscosity law and any pressure history, because both legs then have the same wall stress. It is the best single test of race tracking.

| Plastic | Melt / mold / Te °C | α mm²/s | Mid-plane at Te | Mean at Te | wrong 2π version |
|---|---|---|---|---|---|
| ABS | 240 / 45 / 91 | 0.08479 | **8.059 s** | **5.900 s** | 12.66 s |
| PC | 300 / 100 / 130 | 0.09991 | 8.676 s | 6.844 s | 13.63 s |
| PS | 220 / 35 / 96 | 0.07200 | 7.605 s | 5.063 s | 11.95 s |

The exact series agrees to 4 digits. Frozen layer per wall for that ABS plate (λ = 0.2122): 0.0874 mm at 0.5 s, 0.1236 mm at 1 s, 0.1748 mm at 2 s (17 % of the 2 mm wall).

---

## E. Open questions (only a look at Fusion settles them)

1. Default material; default injection location (centroid?); default Shrinkage Allowance; any machine pressure setting.
2. Place of the Aesthetic Faces command; icons and order of the Setup tab.
3. Today's result names. The help uses two sets ("Fill confidence" / "Confidence of fill", "Solidified plastic" / "Frozen layer fraction"); the first of each is a Fusion page title.
4. Thresholds behind the four fill verdicts, and the Next Steps offered.

## References

Fusion help, base `https://help.autodesk.com/cloudhelp/ENU/Fusion-Simulate/files/`, file name given: A[1] SIM-INJ-MOLDING-SDY-CONCEPT · A[2] SIM-FIM-SET-SUM-CPT, -TSK · A[3] SIM-FIM-NEW-STUDY-TSK, SIM-TUT-9-OPEN · A[4] SIM-TUT-9-SOLVE · A[5] SIM-FIM-PROC-SET-TSK · A[6] SIM-FIM-PROC-SET-CPT · A[7] SIM-FIM-STUDY-MAT-CPT, -PLT-CPT · A[8] SIM-FIM-VIS-GUIDED-RESULTS-CPT · A[9] SIM-FIM-WILL-DEFECT-CPT · A[10] SIM-FIM-INJ-LOC-TSK · A[11] SIM-FIM-INJ-LOC-CPT · A[12] SIM-TUT-9-REVIEW-RESULTS · A[13] SIM-TUT-9-CLONE-RERUN · A[14] SIM-FIM-INJ-PRESSURE-CPT · A[17] SIM-FIM-RESULTS-CPT · A[18] SIM-FIM-WILL-FILL-CPT, SIM-FIM-FILL-CONFIDENCE-CPT · A[19] SIM-FIM-WILL-WARP-CPT, SIM-FIM-DEFLECTION-ALL-RESULT-CPT · A[20] SIM-FIM-WARP-TOLERANCE-RESULT-CPT · A[21] SIM-FIM-VIS-STD-RESULTS-CPT · A[22] SIM-FIM-VIEW-STD-RSLTS-TSK · A[23] SIM-FIM-QUALITY-PREDICT-CPT · A[24] SIM-FIM-SOLID-PLASTIC-END-FILL-CPT · A[25] SIM-FIM-WELD-LINE-RESULT-CPT · A[26] SIM-TUT-9-REVIEW-COMPARE (all `.htm`). A[15] AU2022 CP502638 handout, static.au-uw2-prd.autodesk.com · A[16] Fusion-CloudCredits/files/GUID-97268379-A0C4-4426-8929-2FB3F3FB439C.htm

M[1] Inventor 2014 GUID-2D759720 · M[2] Moldflow Insight 2018 GUID-9DF7DB37 · M[3] MoldflowComm 2015 GUID-BDC315AF, GUID-A4300301 · M[4] Moldflow Communicator 2024 LM_WELD_AND_MELD_LINES · M[5] MoldflowComm GUID-7BC3A8F0 · M[6] MoldflowComm GUID-73BF9FA2, GUID-76E9C735 · M[7] Moldflow "Choosing a mesh type" GUID-4B1EA908 and "Checking the mesh" GUID-3F5F590C · M[8] MoldflowComm "Air traps" · M[9] forums.autodesk.com moldflow-insight-forum td-p/9410147

P[1] Hieber, Shen, J. Non-Newtonian Fluid Mech. 7 (1980) 1-32 (cited in reviews; not opened) · P[2] US patent 7257520 · P[3] International Plastics Handbook, as reproduced at encyclopedia2.thefreedictionary.com/Consistency+Index · P[4] Krebelj et al., Polymers 13 (2021) 138, PMC7795716 (paper only; its code is GPL, do not open) · P[5] review, Polymers 15 (2023) 4220, PMC10649546 · P[6] diva2:21489 · P[7] doi 10.1515/polyeng-2019-0292 · P[8] Stelson, Proc. IMechE B (2003) "Calculating cooling times for polymer injection moulding" · P[9] Tadmor, Broyer, Gutfinger, Polym. Eng. Sci. 14 (1974) 660-665 · P[10] "A brief history of the filling simulation of injection moulding", ResearchGate 245387974 · P[11] US patent 7846533 · P[12] J. Polymers 2013, 720209 · P[13] Univ. Michigan deepblue, "in-mold melt flow ... polystyrene" · P[14] d-nb.info/1343018889 (PAMM 2024, 202400101) · P[15] mdpi.com/1996-1944/19/22/4828 · P[16] revmaterialeplastice.ro "20SANDU IONUT 320" and ResearchGate 365574398 · P[17] Polymers 11 (2019) 326, PMC6419205 · P[18] Polymers 15 (2023) 3147, PMC10385220 · P[19] PMC7388655 · P[20] iris.cnr.it prod_374366 · P[21] PMC13861945

D[1] sirmax.com MAT2216 (Moldflow test report) · D[2] albis.com TerluranGP22 · D[3] LyondellBasell PP primer · D[4] limbus.com.tr Makrolon 2807 (CAMPUS) · D[5] covestro.com Makrolon 2405, 2805 · D[6] albis.com BayblendT65XF, lookpolymers.com · D[7] albis.com UltramidB3S · D[8] BASF A3K · D[9] BASF A3EG6, materialdatacenter.com · D[10] BASF N2320 003, albis.com · D[11] albis.com StyrolutionPS158N · D[12] terhell.mbasehost.de Plexiglas 8N · D[13] Desmopan product range, albis.com

T[1] engicalchub.com, mbplastipro.app cooling-time pages · T[2] ptonline.com "Clamp Tonnage: More is Better, Right?" · T[3] zetarmold.com rib design · T[4] support.moldex3d.com "Shear Stress and Shear Rate Information" (R15, 2022) · T[5] dc.engr.scu.edu/cmdoc/fp_doc/f3f6.frm.html · T[6] foxmolds.com temperature chart · T[7] Wikipedia, HDPE · T[8] nhyscrews.com · T[9] marse.es · T[10] MoldMaking Technology 2017, mmt.epubxp.com/i/877607 · T[11] kunststoff-profi.de flow-length ratio · T[12] fictiv.com wall thickness
