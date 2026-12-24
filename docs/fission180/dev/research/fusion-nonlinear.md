# Fusion SIMULATION workspace, Nonlinear Static Stress study: behaviour spec for Fission 180

Black-box documentation research, done 2026-12-23, for outline §7.18. It adds to
`fusion-simulation.md` (**SIM** below) and lists only what differs from Static Stress. Copy the
behaviour, never Autodesk's icons, text or code.

**Tags.** A[n] Autodesk page, tutorial or Autodesk University (AU) handout; F[n] Autodesk forum; T[n]
third party; R[n] textbook; G guess, and so a recommended Fission 180 choice. **Status.** Confirmed =
an Autodesk source says it; Likely = only a forum or third party says it; Guess = G.

**Limit.** No page could be opened from this sandbox, so facts come from search-engine excerpts and
summaries. Exact label spelling can be slightly off. The best sources date from 2017-2018.

## Summary
- Static Stress plus one real setting: **Number of Steps, default 10**. Loads ramp up **in a straight line**.
  No load curve and no unloading step is documented; time curves belong to Event Simulation.
- Large displacement is **not a tick box**; it is what the study type means.
- Plasticity comes from the material (Material Browser, Physical tab, **Advanced Properties**): Elastic, Plastic
  (table), Elasto-Plastic (Bi-linear) or hyperelastic Mooney-Rivlin. A linear material only gives a **warning**.
- Results are the Static Stress list plus a **Step** slider and a graph over steps, drawn at **true size**.
- A solve that does not converge returns **no** results in Fusion. We can do better by keeping converged steps.

## 1. The study and its settings
### 1.1 What it is for
| Fact | Status | Source |
|---|---|---|
| For large deflection or rotation, material past yield, rubber-like material, and contact that changes while loading. Loads are applied gradually in several increments. | Confirmed | A[1] A[2] |
| It is static: no inertia, no time. Loads that vary with time need Event Simulation. | Confirmed | F[1] F[2] |
| **Sources disagree on contact.** The study-types table lists changing contact as simulated. An older help topic, repeated by a university course, says "boundary condition nonlinearity" is not supported. Forum answers do recommend this study for gaps that close and faces that slide. | Conflict; treat as supported | A[1] T[1] T[2] F[3] |
| Listed as an "Advanced" study: 6 tokens per cloud solve, or included in the Simulation Extension. | Confirmed | A[3] |

### 1.2 Study Settings
| Field | Default | Status | Source and notes |
|---|---|---|---|
| Open with SETUP > MANAGE > **Settings**, or right-click the study in the browser > Settings. | | Confirmed | A[4] F[5] |
| **General** page: **Number of Steps** | **10** | Confirmed | A[4] A[5] F[5]. The handout advises at least 10 with contact and uses 20 in an example. Autodesk's beam lessons use 60 (help) and 100 (older PDF), A[6] A[7]. |
| General: Remove Rigid Body Modes | Off | Confirmed for Static Stress (SIM) | That it also shows here is a guess. |
| General: Contact Detection Tolerance | 0.1 mm | Likely | SIM; T[3] is from 2016. |
| **Mesh** page as in Static Stress (SIM §3.7); **Adaptive Mesh Refinement** page | None | Unknown whether offered here | No source. Fission 180: hide it for this study (G). |
| Number of Result Intervals | n/a | Likely | Event Simulation only, T[2]. One excerpt links it to this study, so check. |
| Large-displacement switch, convergence tolerance, iteration limit, stabilisation | none found | Likely absent | No source mentions them. |

**Fission 180 choice (G).** Show Number of Steps (default 10, range 1 to 1000) and nothing else that
is new on General. Put our solver extras under a closed "Advanced" group, clearly ours: smallest step,
largest number of increments, and "unload after the last step".

## 2. Constraints, loads, ramp and contacts
### 2.1 Constraints and loads
| Item | In this study? | Status | Source and notes |
|---|---|---|---|
| Structural Constraints (Fixed, Pin, Frictionless, Remote) | Yes | Confirmed | A[8] table |
| **Prescribed Displacement** (one of the Structural Constraints) | Yes | Likely | A[9] F[6]. Users drive compression tests with it. 10 mm was called too much in one case, F[7]. |
| Prescribed **Translation / Rotation** (with a curve) | **No** | Confirmed | A[8]. Event Simulation only. Do not mix the two up. |
| Connectors (for example Bolt) | Yes | Confirmed | A[8] |
| Force, Pressure, Moment, Bearing Load, Remote Force and Moment, Hydrostatic Pressure, Gravity | Yes, same dialogs | Guess | No table per study was found. The tutorial uses Force. |
| Angular Global Load | Yes | Confirmed | SIM §3.5 |
| Load direction as the part turns | Force: stays fixed. Pressure: unknown. | Guess | T[2] says follower loads are not supported. CalculiX pressure follows the deformed face, which is also the better physics. |

### 2.2 How the load ramps
- Every load goes from 0 to full value in equal parts: step 5 of 10 is 50 % of all loads (Confirmed by staff,
  F[1] F[2]).
- No editor for load order, load curve or multiplier. The Multiplier curve (Time and Multiplier columns, graph
  icon) sits in Event Simulation dialogs (Likely, F[2] A[10]).
- Unloading: not documented. One AU slide mentions load then unload to find springback, but not clearly for this
  study (Unknown, A[11] T[2]). If Fission 180 adds it, it is our own extension; tests N3 to N5 need it.

### 2.3 Contacts
Contacts Manager, automatic contacts and manual contacts are as in SIM §3.6. The types are Bonded (default,
and used for all automatic contacts), Separation, Sliding, Rough, Offset Bonded and No Contact, which one
page calls **Free** for this study (Confirmed, A[12] A[13]). Self-contact is picked by hand inside one part.

| Field in a contact set | Values and default | Status | Source and notes |
|---|---|---|---|
| **Penetration Type** | **Symmetric (default)** or Unsymmetric. Unsymmetric only checks secondary nodes against primary faces. | Confirmed | A[15] |
| **Max. Activation Distance** | Default value unknown. Must be larger than the gap that will close; training uses about 1.2 to 1.3 times the gap. | Confirmed (exists) | A[14] A[16] F[3]. Too small a value is a common reason for parts passing through each other. |
| Friction coefficient | Label close to "Coefficient of Static Friction"; default unknown | Likely | The excerpt may come from Simulation Mechanical. "Default Friction Coefficient" is Event Simulation. Fission 180: 0 (G). |

## 3. Study Materials
### 3.1 Where nonlinear data is edited
| Fact | Status | Source |
|---|---|---|
| Path: SETUP > MATERIALS > **Manage Physical Materials** opens the Material Browser. Copy a material to Favorites or your own library, open it, **Physical** tab, tick **Advanced Properties**, then click the Advanced Properties button. Clicking the tick box again turns it off. | Confirmed | A[17] A[18] |
| The drop-downs are **Material Model** (Isotropic, ...), **Behavior** (Linear or Nonlinear) and **Type** (Elastic, Plastic, Elasto-Plastic (Bi-linear)). Default: Isotropic, Linear. | Confirmed (2017 handout) | A[5] A[19] |
| Young's modulus, Poisson's ratio and density come from the basic properties, not from this page. | Confirmed | A[5] |
| Units are the material editor's own and can be changed there (a lesson switches to ksi). Stress is entered as pressure, strain has no unit. | Confirmed | A[7] |
| A linear material in this study gives a pre-check **warning**, not an error. It then solves as linear elastic. | Confirmed by staff | F[8] |

### 3.2 Models and fields
| Model | Fields | Rules | Status and source |
|---|---|---|---|
| **Elasto-Plastic (Bi-linear)** | Yield stress, **Tangent Modulus**, **Hardening Rule** | One straight line after yield. | Confirmed, A[5] A[21] |
| **Plastic** (many points) | **Hardening Rule**, **Yield Criterion**, **Initial Yield Stress**, stress-strain table | First two rows (zero and first yield) are made automatically. Slope must never be negative. | Confirmed, A[19] |
| **Elastic** (nonlinear, springs back) | Stress-strain table with tension and compression | At least one negative and one positive point, sorted, 0-0 in the middle. Slope stays positive. Not for Event Simulation. | Confirmed, A[22] |
| **Hyperelastic** (2-constant Mooney-Rivlin) | **A01**, **A10**, **D1** | See §3.3 | Confirmed, A[18] A[23] |
| neo-Hookean, Ogden, Yeoh | Not offered. neo-Hookean is the same as A01 = 0 (standard theory). | | Likely, F[10] |

| Detail | Status | Source |
|---|---|---|
| Hardening Rule: **Isotropic (default)**, Kinematic, Isotropic + Kinematic. | Confirmed | A[5] |
| Yield Criterion: a drop-down of stress measures. The entries were not visible. | Guess: von Mises first | A[19] |
| The table takes **true stress and true strain** (total strain, not plastic strain). | Confirmed; "total" follows from the automatic first yield row | A[5] A[24] |
| **Show Plot** previews the curve and can add points. Curves import from **XML or CSV**. Right-click inserts and deletes rows. | Confirmed | A[22] A[25] |
| Initial Yield Stress (where the curve leaves the straight line) can be lower than the basic Yield Strength (0.2 % offset). | Confirmed | A[7] A[19] |

### 3.3 Hyperelastic details that affect our mapping
| Fact | Status | Source |
|---|---|---|
| **D1 = K / 2** (K = bulk modulus), and shear modulus G = 2 (A10 + A01). Bigger D1 means less compressible. | Confirmed | A[23] A[26] |
| Keep D1 at or below 1000 × (A01 + A10). The Nastran default is exactly that value. | Confirmed | A[18] A[26] |
| A 2018 user found D1 fixed at that value and could not edit it. Help shows it as a field. | Conflict | F[11] |
| Basic properties: choose Type "Generic"; only Density is used. | Confirmed | A[18] |
| **CalculiX uses the inverse:** its D1 = 2 / K, so **D1 (CalculiX) = 1 / D1 (Fusion)**, and the order is C10, C01, D1. | Likely; agrees with our memory of the CalculiX manual | T[4] |

With D1 = 1000 (A10 + A01), K/G = 1000 and Poisson's ratio at rest is 0.4995 (calculated).

### 3.4 The nonlinear library
- Named "Fusion 360 Nonlinear Material Library", now "Fusion Nonlinear Material Library"; picked in the Library
  list of Study Materials (Confirmed, A[17] A[27]).
- In 2017 it held **12 metals**: aluminium 3, copper 2, steel 5, titanium 2 (Confirmed, old, A[11]); a user counted
  about 15 (F[12]). No plastics, and no rubber in any Fusion library (A[23]).
- Only names seen: "Steel - High-Strength, Low-Alloy" (Type Plastic, with a curve) and a stainless steel (A[19] F[13]).
- Most ordinary metals work once a copy is set to Bi-linear (Likely, accepted answer, F[12]).
- Fission 180 needs its own small library with published sources. Do not copy Fusion's numbers.

## 4. Results
| Fact | Status | Source |
|---|---|---|
| Types: Safety Factor, Stress, Displacement, Reaction Force (and Moment), Strain, Contact Pressure. | Confirmed | A[5] |
| Stress: Von Mises (default), principal, normal, shear. Strain: **Equivalent**, normal, shear, principal. | Confirmed | A[5] |
| A separate **plastic (permanent) strain** result for this study | **Not found.** Autodesk's blog names plastic strain only for Event Simulation. | A[28] |
| True or engineering stress in the results? | Unknown. Autodesk Nastran has a switch; none was found in Fusion. | A[24] |
| A **Step** selector sits near the legend: drag it, type a number (decimals allowed), or use arrows to jump between solved steps. Values between steps are **interpolated**. | Confirmed | A[29] |
| **Transient Results Plot**: a graph icon at the legend plots the shown result against step. Lessons use the maximum von Mises, displacement and minimum safety factor. Probe graphs are likely too. | Confirmed | A[5] A[6] A[7] F[14] |
| Deformation: **Actual** (true size) by default. | Confirmed | A[29], SIM §5.6 |
| **Animate** runs through the steps; at most 100 animation steps. | Confirmed | A[30] |
| **Safety Factor is unchanged**: yield ÷ von Mises. The lesson beam ends near 0.7 and passes 1.0 at about step 26 of 60, and this is read as the load where the part gives way. | Confirmed | A[6] A[31] |
| Results of a failed solve | **None at all**, not even converged steps | F[5] |

**Fission 180 choices (G).** Open on the last step. Add **Equivalent Plastic Strain** under Strain, and
say in the docs that it is ours. Keep safety factor = yield ÷ von Mises. Keep converged steps after a
failure, with a clear note of how much of the load was reached.

## 5. Limits, typical errors and unknowns
### 5.1 What goes wrong for people
| Situation | Cause and usual advice (our words) | Source |
|---|---|---|
| "Maximum number of bisections reached" (Nastran codes E5075, E5076). The solver kept halving the step until it gave up. | Too few steps; an unstable or loose part; a sudden stiffness change; too much load. Raise Number of Steps first. | F[15] F[16] |
| Fails on the **first** step | Something is not held by a constraint or a closed contact. Add a support to test. A part that is meant to spin freely does not belong in this study. | F (thread unclear), F[4] |
| Fails late in the ramp | Load is above what the part can carry (plastic collapse), or far too high for a soft material. | F (thread unclear), G |
| Parts pass through each other | Contact left Bonded or missing, or Max. Activation Distance smaller than the gap; or linear study used. | F[3] |
| "Invalid or incomplete table data" | Table without the 0-0 point, or first yield point not on the line stress = E × strain. | A[32] |
| Material error on solve | Missing plastic data, or a non-isotropic material. | F[13] A[20] |
| Rubber does not converge | Mooney-Rivlin constants unstable in that range, or D1 too high. Test the setup first with a simple material. | F[10] F[16] |

A user could not get a very flexible cantilever to converge in Fusion at all (F[18]); N1 is our chance to do better.

### 5.2 CalculiX notes for builders (G, names checked in `src/Mod/Fem`)
| Need | Mapping |
|---|---|
| Large displacement | `GeometricalNonlinearity` = "nonlinear" (`*STEP, NLGEOM`). FreeCAD's default is "linear". |
| Steps | N equal output points; automatic step cutting must still be allowed. A cut step must not change what "step 5 of 10" means. |
| Plastic table | `MaterialMechanicalNonlinear.YieldPoints` wants "stress, **plastic** strain". From Fusion-style input: plastic strain = total true strain - stress / E. Bi-linear slope: H = E Et / (E - Et). |
| Hardening | "isotropic hardening" or "kinematic hardening". No combined rule there today. |
| Rubber | No `*HYPERELASTIC` writer exists yet. Mind the D1 inverse in §3.3. |

### 5.3 Unknown: only a screenshot from Luca's Fusion settles these
(1) Every page of Study Settings for this study, and whether Adaptive Mesh Refinement shows. (2) The manual
contact dialog: friction label, default friction, default Max. Activation Distance. (3) Advanced Properties for
each Type: labels, Yield Criterion list, whether D1 is editable. (4) The Strain result list: any plastic strain?
(5) Names in the Nonlinear library today. (6) Old results viewer or online viewer.

## 6. Reference problems for validation
Every value was computed here in Python. Cross-checks: elastica by elliptic integrals and by integrating the
differential equation (agree to 1e-11); N3 by integrating the stress; rubber by numerical derivative or
integral; N4 and N5 with a small 1D finite-element program. N2, N6 and N9 are formula only.

### N1. Large-deflection cantilever, dead tip load (Bisshopp & Drucker 1945 [R1], Mattiasson 1981 [R2])
With α = PL²/EI and k² = (1 + sin θ_tip)/2, sin φ = 1/(k√2): √α = K(k) - F(φ,k),
w/L = 1 - (2/√α)[E(k) - E(φ,k)], u/L = 1 - √(2 sin θ_tip / α). Mattiasson's 0.49346 (α = 2) and 0.81061
(α = 10), quoted in [R3], match.

| α | w/L (down) | u/L (inward) | θ_tip (rad) | Linear w/L |
|---|---|---|---|---|
| 1 | 0.3017 | 0.0564 | 0.4614 | 0.3333 |
| 3 | 0.6033 | 0.2544 | 0.9860 | 1.0000 |
| 5 | 0.7138 | 0.3876 | 1.2154 | 1.6667 |
| 10 | 0.8106 | 0.5550 | 1.4303 | 3.3333 |

Model: 100 × 10 × 1 mm, E = 210 000 MPa, **ν = 0** (a wide strip with ν = 0.3 is up to 10 % stiffer),
EI = 175 000 N·mm². α = 1 is P = 17.5 N (w = 30.17 mm); α = 3 is P = 52.5 N (w = 60.33, u = 25.44 mm).

### N2. Pure bending into a circle (exact; curvature = M/EI)
With φ = ML/EI: x/L = sin φ / φ, y/L = (1 - cos φ)/φ. Quarter circle (φ = π/2): 0.6366, 0.6366. Half circle:
0.0000, 0.6366. Full circle, M = 2π EI/L: 0, 0. The N1 strip needs M = 2748.9 N·mm for a quarter circle.
Surface strain is φt/(2L); keep it below 1 %.

### N3. Elastic-plastic bending of a rectangular beam, and springback (standard plasticity text, e.g. [R4])
No hardening, r = κ/κ_y: **M/M_y = 1.5 [1 - 1/(3r²)]** for r ≥ 1; M_y = σ_y b h²/6; κ_y = 2σ_y/(E h).
The elastic core is h/r high. After elastic unloading: κ_res/κ_y = r - M/M_y; surface stress/σ_y = 1 - M/M_y;
stress at the edge of the old core/σ_y = 1 - M/(M_y r). (Tension side.) Limit r → ∞: M/M_y = 1.5.

| r | M/M_y | κ_res/κ_y | Surface residual/σ_y | Core-edge residual/σ_y |
|---|---|---|---|---|
| 2 | 1.3750 | 0.6250 | -0.3750 | 0.3125 |
| 3 | 1.4444 | 1.5556 | -0.4444 | 0.5185 |

Model: b = 10, h = 20, L = 200 mm, E = 200 000, σ_y = 250 MPa. M_y = 166 667 N·mm, κ_y = 1.25e-4 /mm.
r = 2: M = 229 167 N·mm, end moves 4.999 mm, and 1.562 mm stays after unloading. Drive the end **rotation**
(0.05 rad), because the moment curve is nearly flat.

### N4. Thick cylinder under internal pressure, plane strain, no hardening (Hill 1950 [R5]; used in [R6])
Plastic front at c, with Y' = 2σ_y/√3: p = Y'[ln(c/a) + ½(1 - c²/b²)], u_b = Y'(1 - ν²)c²/(E b), collapse
p = Y' ln(b/a). Residual hoop stress at the bore = Y' - p - p(b² + a²)/(b² - a²).
a = 100, b = 200 mm, E = 210 000, ν = 0.3, σ_y = 240 MPa:

| c (mm) | p (MPa) | u_b formula (mm) | Residual hoop at bore (MPa) |
|---|---|---|---|
| 100 (first yield) | 103.9 | 0.0600 | 0 |
| 150 | 173.0 | 0.1351 | -184.2 |
| 200 (**collapse**) | **192.1** | 0.2402 | n/a |

Collapse 0.19209 GPa is quoted for exactly this case in [R6]. The formula is slightly approximate for von
Mises with ν = 0.3: our 1D program gives u_b = 0.1355 at p = 172.988 (+0.3 %) and 0.2056 at p = 190
(formula 0.2008, 2.3 % off). Test below 180 MPa with a 1 % limit. The Tresca collapse is 166.4 MPa.

### N5. Thick sphere, internal pressure, no hardening (exact for von Mises; [R5]) - the better golden test
p = 2σ_y ln(c/a) + (2σ_y/3)(1 - c³/b³); u_b = σ_y(1 - ν)c³/(E b²); collapse p = 2σ_y ln(b/a). Same data as N4:
first yield 140.0; c = 120: p = 213.0, u_b = 0.0346; c = 150: p = 287.1, u_b = 0.0675; **collapse 332.7 MPa**.
Residual hoop at the bore for c = 120 is -125.1 MPa. Above p = 280 the bore yields again on unloading, so do
not use the elastic unloading formula there. Our 1D program agrees within 0.02 % at c = 120 and 150.

### N6. Bi-linear bar (hand check of table and tangent modulus)
E = 200 000, σ_y = 250, Et = 2000 MPa, true stress 300 MPa: total true strain = σ_y/E + (300 - 250)/Et =
**0.02625**; plastic strain **0.02475**; H = E Et/(E - Et) = 2020 MPa. Bar length change = L(e^0.02625 - 1) = 2.660 %.

### N7. Rubber: simple states (incompressible Mooney-Rivlin; Treloar [R7], Rivlin)
Nominal stress P (force / original area), stretch λ, G = 2(C10 + C01):
one-way pull P = 2(λ - λ⁻²)(C10 + C01/λ); two-way pull P = 2(λ - λ⁻⁵)(C10 + C01 λ²);
wide strip P = G(λ - λ⁻³); simple shear τ = Gγ, and σ11 - σ22 = Gγ² (so γ = 1 gives τ = G). Values for G = 1 MPa:

| λ | One-way, neo-Hookean | One-way, C10 0.4, C01 0.1 | Two-way, neo-Hookean | Two-way, C10 0.4, C01 0.1 | Wide strip (both) |
|---|---|---|---|---|---|
| 0.75 | -1.0278 | -1.0963 | -3.4640 | -3.1609 | -1.6204 |
| 1.5 | 1.0556 | 0.9852 | 1.3683 | 1.7104 | 1.2037 |
| 2 | 1.7500 | 1.5750 | 1.9688 | 3.1500 | 1.8750 |

Neo-Hookean means C10 = 0.5, C01 = 0. With K/G = 1000 (the Fusion limit for D1), one-way values drop by at most
0.2 % and two-way by up to 0.5 % at λ = 2 (1.7 % at λ = 3), so set the pass limit to match.

### N8. Inflating a thick rubber sphere or cylinder (incompressible, [R8]); outer/inner radius B/A = 2, G = 1 MPa
λa, λb = deformed/original radius inside and outside. Sphere: λb³ = 1 + (λa³ - 1)(A/B)³ and p = f(λb) - f(λa) with
f(λ) = C10(4/λ + 1/λ⁴) + C01(2/λ² - 4λ). Cylinder with fixed length: λb² = 1 + (λa² - 1)(A/B)² and
p = G[ln(λa/λb) + ½(λb⁻² - λa⁻²)].

| λa | Sphere λb | Sphere p, neo-Hookean | Sphere p, C10 0.4, C01 0.1 | Cylinder λb | Cylinder p (both) |
|---|---|---|---|---|---|
| 1.25 | 1.0382 | 0.5519 | 0.5837 | 1.0680 | 0.2757 |
| 1.5 | 1.0905 | 0.7554 | 0.8474 | 1.1456 | 0.4282 |

The neo-Hookean sphere **snaps**: p is 0.8069 at λa = 2 but 0.6345 at λa = 3. Stay at λa ≤ 1.5 with pressure loading.

### N9. Hertz contact ([R9]); 1/E* = (1 - ν1²)/E1 + (1 - ν2²)/E2, no friction
Sphere: a = (3FR/4E*)^⅓, p0 = 3F/(2πa²), approach d = a²/R. Cylinder (F' per length): a = √(4F'R/πE*), p0 = 2F'/(πa).

| Case | E* (MPa) | a (mm) | p0 (MPa) | d (mm) |
|---|---|---|---|---|
| Steel ball R 10 on **rigid** flat, 1000 N | 230 769 | 0.3191 | 4688 | 0.01018 |
| Steel cylinder R 50 on aluminium block (70 000, 0.3), 35 000 N/mm | 57 692 | 6.215 | 3585 | n/a |

The last case follows the 2D NAFEMS roller benchmark [R10]; its data are from memory (G), the numbers from the
formula. Aim for 10 or more elements across the contact width; expect p0 within 5 %, a within one element.
Friction check: a block pressed with N slides at exactly μN.

### Which to use as golden tests (G)
N1 (α = 1 and 3), N3 (r = 2 with unloading), N5 (c = 120 and collapse), N6, N7 (one element, λ = 1.5 and 2), N8
(λa = 1.25), N9 (rigid flat). A collapse test passes when the solve **stops** within 1 to 2 % of the limit load.

## References
`FS/` = https://help.autodesk.com/cloudhelp/ENU/Fusion-Simulate/files/ ; `FH/` = https://help.autodesk.com/view/fusion360/ENU/?guid= ;
`FC/` = https://forums.autodesk.com/t5/ ; `AR/` = https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/

- A[1] Study types table (page not certain; excerpt also cites A[2]) and FH/GUID-584BEC15-41E6-4466-9705-5464748227BF. A[2] FH/GUID-8CC26683-A6DD-4FDC-80BD-0DC40D7ACAF2. A[3] Flex rates: https://www.autodesk.com/support/technical/article/caas/tsarticles/ts/5WUry7aqlNcPajPiVMgosR.html
- A[4] AU MFG225930 (Fiedler), results handout. A[5] AU 2017 MFG124427 (Fiedler), nonlinear handout; both on static.au-uw2-prd.autodesk.com. A[6] Tutorial: FS/GUID-F60CF732-772C-496B-B480-290FB2EFA7BE.htm, Activity 4 FS/GUID-63BEE2EF-849E-4132-A0F2-1B8CA0629393.htm. A[7] Lesson PDF "Nonlinear_Static_Stress-v2.pdf" on damassets.autodesk.net
- A[8] FS/SIM-CONSTRAINT-TYPES.htm. A[9] FS/SIM-PRESCRIBED-DISPLACEMENT-CONCEPT.htm. A[10] FS/EVENTSIM-QUASISTATIC-TASK.htm. A[11] AU MFG124427 slides. A[12] FS/SIM-CONTACT-TYPES.htm. A[13] Contacts Manager: SIM-CONTACT-MANAGER-CONCEPT. A[14] FH/SIM-EDIT-CONTACT-PAIRS. A[15] FS/SIM-CONTACT-PENETRATION.htm. A[16] Training PDF "Contact sets" (files.upskill-dev.autodesk.com)
- A[17] Apply materials: GUID-B13CC32E-E173-420E-B898-7FB512FD006C. A[18] FS/GUID-B6C9DD0F-0CC5-43F9-BD94-49EDF335BF19.htm. A[19] FS/SIM-DEF-PLASTIC-NL-MATERIAL.htm and Activity 2 GUID-68F59CC3-AF33-42F9-827C-F0671D2656AF. A[20] AR/Some-components-are-using-a-material-with-invalid-properties-in-simulation-precheck-in-Fusion-360.html. A[21] https://www.autodesk.com/products/fusion-360/blog/may-30-2017-update-whats-new/ A[22] FS/GUID-9168B607-25C9-4F54-B22F-C984C7D7080F.htm
- A[23] FS/SIM-HYPERELASTIC-MATERIALS-CONCEPT.htm and theory FS/GUID-471E915A-FAEC-45F0-8046-9C5EC14A521E.htm. A[24] "Understanding stress results from a nonlinear analysis in Autodesk Nastran" (Nastran). A[25] AR/Define-Stress-Strain-Curve-for-a-Custom-Nonlinear-Material-in-Fusion-360.html. A[26] Autodesk Nastran MATHP: NSTRN-Reference GUID-1237094A-432A-489F-860C-DBCD20110F74. A[27] FH/... contextId=GD-SELECT-MATERIAL. A[28] https://www.autodesk.com/products/fusion-360/blog/autodesk-fusion-360-basics-simulation-tools/ (source page not certain)
- A[29] FH/GUID-F5EEE116-956B-47AE-89B5-EDB73708344E. A[30] FH/SIM-ANIMATE-CONCEPT. A[31] FS/SIM-SAFETY-FACTOR-CALC-CONCEPT.htm. A[32] AR/Error-INVALID-OR-INCOMPLETE-TABLE-DATA-FOR-NONLINEAR-MATERIAL-when-using-nonlinear-material-in-Fusion-360-Simulation.html
- Forum threads (FC/, number is the thread id `td-p/`): F[1] 9044702. F[2] 9319796. F[3] 12542422 (m-p). F[4] 13277265. F[5] 11823284. F[6] 12727447. F[7] 10210816. F[8] 9221962, 8703826. F[10] 8132040, 8180031. F[11] 7858142. F[12] 7577747. F[13] 13992738. F[14] 8041414. F[15] 7843256. F[16] 8180031; 12743602 (Inventor Nastran). F[18] 13921244
- T[1] UNSW: https://www.making.unsw.edu.au/learn/simulation-learning-modules/ T[2] https://fusion-guide.vercel.app/docs/11-simulation-generative/nonlinear-static-stress/ T[3] https://www.norwegiancreations.com/2016/07/basic-static-stress-simulation-in-fusion-360/ T[4] https://rsmith.home.xs4all.nl/engineering/mooney-rivlin-rubber-data-for-calculix.html
- R[1] Bisshopp & Drucker, Q. Appl. Math. 3 (1945) 272-275. R[2] Mattiasson, Int. J. Numer. Meth. Eng. 17 (1981) 145-153, doi 10.1002/nme.1620170113. R[3] COMPDYN 2019 paper, https://par.nsf.gov/servlets/purl/10120737. R[6] arXiv 2405.04970, citing de Souza Neto, Perić & Owen, Computational Methods for Plasticity, Wiley 2008
- Cited from memory, not opened; the formulas were re-derived or checked numerically: R[4] Chakrabarty, Theory of Plasticity. R[5] Hill, The Mathematical Theory of Plasticity, 1950. R[7] Treloar, The Physics of Rubber Elasticity. R[8] Green & Zerna, Theoretical Elasticity. R[9] Johnson, Contact Mechanics, 1985. R[10] NAFEMS, Advanced Finite Element Contact Benchmarks, 2006, Benchmark 1
