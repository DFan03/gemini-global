# Three-State Turnover Physics & Unbiased MD Checklist

Use this protocol to evaluate every engineered enzyme variant across the full catalytic cycle (`State 1 -> State 2 -> State 3`) using pure physical, unbiased explicit-solvent MD (`dt = 2.0 fs`, zero HMR shortcuts, crystal-verified active-site protonation).

---

## 1. General Simulation Hygiene (All States)
- [ ] **Intact Full-Length Multi-Chain / Glycosylated Substrate:** Never crop a domain-coupled or glycosylated substrate down to an isolated peptide or single domain if distant loops, partner chains, or glycans form steric/electrostatic wedges.
- [ ] **Active-Site Protonation Lock:** Assign catalytic nucleophile/general-base/general-acid protonation states from high-resolution crystal/neutron structures and mechanistic pKa expectations (e.g., thiolate/imidazolinium ion pair vs neutral dyad). Never silently accept blind default `tleap`/`pdb2gmx` protonation on catalytic residues.
- [ ] **Timestep & Solvent:** Run explicit water + physiological salt at `dt = 2.0 fs` with SHAKE/LINCS on X–H bonds only (no hydrogen mass repartitioning [HMR] for catalytic kinetics or active-site geometry audits).
- [ ] **Strict `2/2` Seed Repeatability:** Run at least two independent velocity/coordinate seeds per candidate at screening and confirmation stages; reject single-seed flukes.
- [ ] **Pre-MD Glycine & Covalent `TI1` Hygiene:** Before launching GPU MD, verify that catalytic-flanking and remodeled-loop glycines passed the **Ramachandran `(\phi,\psi)` audit** (obligate positive-`\phi` `\alpha_L` glycines frozen; steric-clearance glycines preserved) and that AF3 covalent / tetrahedral-intermediate (`TI1`) geometry was used strictly as a **binary pre-MD sanity rejector**—never as a ranking score (over-packing `TI1` degrades `State 1` substrate binding or `State 3` product release).

---

## 2. `State 1` — Substrate Docking, Harmonic-Well Alignment & Anti-Stickiness
**Goal:** Verify that the target reactive residue/bond enters the catalytic well productively without getting kinetically trapped on non-productive exosites or glycan rims.

- [ ] **Harmonic-Well Alignment (`d_eq` & `< 4.5 Å` Dwell):**
  - Measure heavy-atom nucleophilic attack distance (`d_attack`, e.g. catalytic nucleophile/water O or S to substrate electrophilic carbonyl/scissile atom) across unrestrained trajectories.
  - Require equilibrium well center `d_eq` within productive reaction range and sustained `< 4.5 Å` (or reaction-specific threshold) occupancy matching or exceeding the Positive Control.
- [ ] **Anti-Stickiness (`ΔContacts(Parked − Reactive)`):**
  - Quantify heavy-atom interface contacts (`< 4.5 Å` or `< 6.0 Å`) when the substrate is parked off-pocket versus productively seated in the active site.
  - Require `ΔContacts(Parked − Reactive) <= 0` (or strongly biased toward reactive seating) so engineered surface patches do not create an off-pathway hydrophobic/electrostatic sink.
  - Enforce both a contact floor (prevents instant ballistic dissociation before catalysis) and a contact ceiling (prevents non-specific Velcro clamping).
- [ ] **Pre-Reaction Binding Energy (`ΔG_pre`):**
  - Compute unbiased `MM-GBSA` (or equivalent implicit-solvent post-processing on explicit-solvent frames) for `State 1` (`ΔG_pre`) to anchor the `State 3 - State 1` turnover differential.

---

## 3. `State 2` — Covalent / Ternary Catalysis & `50 ns` Plateau
**Goal:** Confirm that the covalent acyl-/thioester/glycosyl-enzyme intermediate (or cofactor-bound ternary enzyme–substrate complex) maintains productive chemistry long enough for nucleophilic/co-substrate attack while avoiding hydrolytic side-reactions.

- [ ] **Dual-Protonation Co-Substrate Seeding:**
  - When a small-molecule donor/acceptor has an assay-relevant `pKa` near reaction pH (e.g., primary amine `H3N+` vs neutral `NH2`, or protonated vs deprotonated acid/thiol), seed and simulate **both protonation microstates** explicitly across independent trajectories.
- [ ] **Catalytic-Dyad / Triad Geometry:**
  - Track catalytic base–nucleophile hydrogen-bond distance, oxyanion-hole H-bond persistence, and backbone/loop `RMSD` around the catalytic floor (confirming zero collapse or rotamer flip away from the intermediate).
- [ ] **Bürgi–Dunitz Attack Trajectory & Reactive Water Exclusion:**
  - For nucleophilic addition/transfer onto a covalent intermediate, audit co-substrate approach distance (`<= 3.5–4.0 Å`) and Bürgi–Dunitz angle (`~100°–115°` onto the `C=O` plane).
  - Simultaneously count catalytic-pocket water occupancy within `3.5–4.0 Å` of the electrophilic center; verify that engineered pocket widening does **not** flood the intermediate with hydrolytic water (which drives unwanted hydrolysis/deamidation over productive transfer).
- [ ] **`50 ns` Confirmation & `20–50 ns` Plateau Audit:**
  - Never stop finalist validation at `10 ns`. Extend leads to `>= 50 ns` (`2/2` seeds) and score metrics over the **`20–50 ns` plateau window**.
  - Explicitly check for **late drift (`20–50 ns`)**: delayed catalytic-dyad separation, progressive water influx, or gradual loop collapse into the donor tunnel.

---

## 4. `State 3` — Product Release, Exosite Decay & `idecomp=1` Audit
**Goal:** Prove that once the reaction completes, the modified macromolecular product releases cleanly without blocking subsequent catalytic cycles (product inhibition).

- [ ] **Pocket Ejection & Exosite Contact Decay:**
  - Seed from the post-reaction covalent-cleaved/transferred product complex (`State 3`) and track product–active-site separation distance and active-site contact decay over `20–50 ns` (`2/2` seeds).
  - Confirm that newly formed product moieties do not lock into the catalytic cleft or rear co-substrate tunnel.
- [ ] **Unbiased Pre/Post Turnover Differential (`ΔG_post` & `ΔE_turnover`):**
  - Compute unbiased `State 3` product binding energy (`ΔG_post`) using the identical `MM-GBSA` settings as `State 1` (`ΔG_pre`).
  - Evaluate **`ΔE_turnover = ΔG_post − ΔG_pre`**: favorable turnover requires `ΔG_post` to be significantly less favorable (less negative) than `ΔG_pre` (positive `ΔE_turnover`), matching or beating the Positive and Benchmark Controls.
- [ ] **Finite-Box Grazing vs. Persistent Clamping (`idecomp=1`):**
  - In periodic simulation boxes, an unbound macromolecular product can diffuse across the box and transiently graze distal surface patches, artificially inflating late-frame contact counts or bulk `ΔG_post`.
  - Run per-residue energy decomposition (**`idecomp=1`**) over `20–50 ns` to distinguish benign **finite-box grazing** (transient `< 0.5–1.0 kcal/mol` peripheral encounters with active-site separation `> 10 Å`) from **persistent residue clamping** (sustained `<= -2.0 kcal/mol` salt-bridge/hydrophobic lock holding the product at the active-site rim or exosite). Reject variants showing persistent active-site/exosite clamping.
- [ ] **Optional SMD Secondary Cross-Check:**
  - If Steered MD (SMD) unbinding work (`W`) is run for illustrative movie generation or secondary orthogonal validation, verify strong quantitative correlation (`r >= 0.85`) against unbiased release metrics (`ΔE_turnover` / pocket-ejection rate) across controls before citing SMD numbers.

---

## 5. Pre-Order Control Cross-Validation Checklist
Before locking any design roster for synthesis, assemble a visual cross-validation dossier verifying:
- [ ] **Control Separation:** Clear statistical separation between `Positive Control` (WT + native substrate), `Dead Negative Control` (WT + bulky target substrate / catalytic-null), and `Published Benchmark Control`.
- [ ] **Negative-SAR Kill-Switch Rejection:** Known literature loss-of-function or product-trapped variants fail the exact same pipeline gates cleanly (`0` false positives among negative controls).
- [ ] **Two-Method Agreement & Replicate Precision:** Concordance across independent observables (e.g., unbiased `ΔE_turnover` + reactive-geometry dwell, or unbiased MD + optional `r >= 0.85` SMD) and tight `2/2` seed variance.
- [ ] **Honest Classical-MD Limits Disclosure:** Document explicitly in every validation proof that classical fixed-charge MD captures conformational sampling, steric/glycan relief, non-covalent `ΔΔG`, and geometric pre-organization—not quantum bond-making/breaking barriers (`k_cat` transition states), dynamic `pKa` shifts during catalysis, or macroscopic aggregation kinetics.
