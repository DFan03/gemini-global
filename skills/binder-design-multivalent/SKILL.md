---
name: binder-design-multivalent
description: >-
  Multivalent, cooperative AND-gate, and heterobivalent binder design rules; invoke
  AFTER loading binder-design when engineering two-site cooperative switches,
  domain-insertion/composite topologies, anchor attenuation ladders, or fusion controls.
---

# Multivalent & Cooperative AND-Gate Binder Playbook

**Parent skill:** `binder-design` (`~/.gemini/skills/binder-design/SKILL.md` — **load first**).

## 1. Thermodynamics, Sequential Flow & Anchor-Dominance Ceiling
- [ ] **Inverted Sequential Flow (`Filter M1 -> Anchor M2`):** Design and validate the scarce/selective filter module (**`M1`**) FIRST on intact full-length target, then attach and tune the protein anchor (**`M2`**) SECOND with a **`4–6 Å`** flex cushion (`m2_ctld_c45 = 0`; eliminates `56 Å` `M2`-first blind spans).
- [ ] **Over-Anchored Ceiling (`ΔG_anchor ∈ [-5, -8] kcal/mol`, NEVER `< -9 kcal/mol`) & Detuned BSA Window (`W11-39`):** Deliberately detune **`M2`** to weak-to-moderate affinity (**`Kd_2 ~ 0.5–5 µM`**) and align geometry BSA gates to **`500–950 Å²` (`s4_contacts >= 5, hinge_max <= 2`)** — NEVER `bsa_min_A2 >= 1150 Å²`, which falsely rejected `60/61` compact `70–95 aa` Track 2 DI anchors (`w12_di_052/021/033/029/011/055/010`, `BSA = 568–910 Å²`). Bare aglycone target must wash off (`t_1/2 < 1 s`) while cis-bivalent `M1 + M2` captures at **`5–50 nM`** (`Glyco >> Bare` `Δ >= +0.10`). Do NOT gate attenuation rungs on `dual_prot_ipTM - bare_prot_ipTM`; rank attenuation mutations ONLY via `StaB-ddG + ThermoMPNN-D + tmol` + AF3 pose `RMSD <= 1.5 Å`.
- [ ] **Matched-Affinity Cooperativity, 3-Tier Affinity Ladder & Register-Preservation Law (`W11-55`):** Lock & maximize the glycan pocket FIRST (`Kd_glycan ~ 5–50 µM`, `380–550 Å²`, `pair_iptm >= 0.70`, `0` sugar BUNS), THEN grow a rigid protein foot across `3–5` MD medoids using a **3-tier hydrophobic-bias ladder** targeting $K_{d,\text{dual}} = (K_{d,\text{prot}} \cdot K_{d,\text{glycan}}) / C_{\text{eff,net}}$: **Tier 1 Conservative** (`250–350 Å²`, `65–75%` polar, `W/F/Y/I/L/M = -2.0`), **Tier 2 Balanced Match** (`350–450 Å²`, `50–65%` polar + 1 anchor, `W/F/I/L/M = -0.75 to -1.0`), **Tier 3 Aggressive** (`450–550 Å²`, `1–2` interior hydrophobic contacts, polar rim). Replace artificial bare-protein zeroing with the **Register-Preservation Gate (`<= 2.5–3.0 Å`)**: `bare ipTM ∈ [0.25, 0.55]` is allowed if the bound protein register stays within `<= 2.5–3.0 Å` of holo and weaker than holo (`Glyco > Bare`). For `C3`-symmetric lectin scaffolds (`1AFB`, etc.), enforce **BOTH `2×` homodimer AND `3×` homotrimer `ipTM < 0.25`**. Foot-knockout / control variants are optional for follow-up mechanistic confirmation and must **NOT** consume initial design-screening compute/budget when the PI prioritizes testing candidate designs first.
- [ ] **Mandatory Wet-Lab Benchmark Controls:** Always include **`2–3` un-detuned (`R0`, full-strength `M2`) positive controls** alongside detuned `R1/R2` AND-gate leads to benchmark fold and binding geometry.

## 2. Topology Hierarchy (`NO-GO #4` Ban on Flexible `GS`-Linkers)
- [ ] **Mandatory 3D Exit-Vector Pre-Flight Audit & Geometry Blueprint (`W11-66`):** Before attaching any oligomerization stalk/bundle to binder heads, ALWAYS measure 3D attachment `Cα–Cα` distances, radial distance `r` from the oligomer axis, and exit tangent vector (inward vs outward) on the target-bound complex, AND deliver a graphical schematic of chain growth, reach, and free-terminus end. Never fuse a short rigid helix (`5-aa AEAAK`) onto outward termini `61–65 Å` apart (`gal3c_wt` `r=35.5–38.0 Å` -> `Δr ≈ 26 Å` to `r=9.2 Å` C3 stalk -> splay, torn glycan bonds, or `5IZS` `B↔C` domain swap).
- [ ] **Fixed-Head 3D Coordinate Law, `HEAD_POSE_DRIFT` Gate & Stop-on-`0/5`-Failure (`W11-67`):** When connecting multivalent binder heads to a trimer/oligomer bundle, keep the bound heads **100% FIXED in their target-bound 3D coordinates** (NEVER substitute a free-floating floppy `GS`-linker sweep such as `8 → 10 → 12 → 14 aa`, where AF3's stalk prior rotates heads inward and tears `A3G3F` covalent bonds `0/5`). Use rigid **fold-integrated extensions** or **topological loop rewiring / circular permutation** so the terminus points naturally into the trimer COM axis ray `(O, û)` away from the target at compact height (`z* ≈ 0–20 Å`, coiled-coil radius `r ≈ 7–11 Å`). Every multivalent/trimer scorer MUST check **`HEAD_POSE_DRIFT <= 2.0 Å` / `<= 15°`** vs the fixed bound reference (flagging `HEAD_ROTATED` immediately instead of "linker too short"), and automated sweep/bisect controllers MUST halt immediately on Step 1 `0/5` intact target/glycan geometry instead of escalating.
- **Strict Linker Hygiene:** Enforce `0 Cys / 0 Pro / 0 N-X-S/T sequon` on all *de novo* linkers/anchors; **NEVER** use `15+ aa` linkers (off-site roaming) or break internal loops on BOTH domains (creates two disconnected chains `A` + `B`). Avoid floppy flexible `GS`-linkers between independent modules:
  1. **Priority 1 — Single-Domain Rigid Composite (`0` linker):** One rigid domain (`apo_pLDDT >= 88`, `apo_ca_rmsd <= 1.5 Å`) bridging both epitopes (`BSA_prot 650–950 Å²`).
  2. **Priority 2 — Short/Rigid Dual-Tethered Domain Insertion:** `Host_1 – L1(2–4 aa) – Guest(d_NC <= 12.0 Å, <= 14 Å max; ANY fold: pure α, pure β, or α+β — never restrict to 4-helix only!) – L2(2–4 aa) – Host_2`. Pre-cut loop audit MUST verify `rASA >= 0.40` and `>= 3 aa` clearance from disulfide caps, native Prolines, and the active binding face (**`W11-35b` proof:** inserting `d_NC = 25.7–26.0 Å` `099_R2` across 3-aa hinges tore split `A2_step26` open `junction_CA_gap = 43.6–47.5 Å`, `A2_RMSD = 27–33 Å`, driving `215–333` `M1–M1` contacts & `hd_ipTM = 0.32–0.50`).
  3. **Priority 3 — Tier-2 Circular Permutation (`+ L_cp`) / Short Linear Comparator (`<= 6–10 aa`):** Use ONLY as comparators when native termini geometry forces long spans or apo self-occlusion.

## 3. Fusion MSA Padding, 5 AF3 Gates & Wet-Lab Maturation
- [ ] **Linear & Split-Host DI MSA Padding (`W11-22`):** For natural-domain hosts (`Gal3C`, etc.) in linear fusions, pad `'-'` over the partner + linker (`templates=[]`, `pairedMsa=""`). For **Domain Insertion**, split every host homolog row at cut index `k` and insert **`'-' * len(L1 + Guest + L2)`** inside the split so `Host_1` and `Host_2` align to their native columns.
- [ ] **All 5 Mandatory Fusion AF3 Gates (`>= 5` unseen seeds at freeze):**
  1. `apo` monomer fold integrity (`apo_pLDDT >= 85`, `apo_intra <= 10`, `apo_noncollapse_ok = 1`).
  2. **`apo 2x` homodimer domain-swap check (`homodimer_ipSAE < 0.30` AND `homodimer_ipTM < 0.25`)**.
  3. `apo` non-self-occlusion (both `M1` and `M2` binding faces solvent-exposed).
  4. Intact full-length holo dual engagement (`M1` + `M2` simultaneously engaged, `0` `2.2 Å` clashes).
  5. Intact `bare` + off-site decoy selectivity (`full994_bare` low `Δ >= +0.10`, `N523_only` / `dual` `sel_ok = 1`) + **`3` matched ablation controls** (`M1-dead`, `M2-dead`, `double-null`, gated on `dual_iptm < 0.35`, not random box contacts).
- [ ] **Wet-Lab Directed Evolution & Assay Rules (Phase 6):** Run combinatorial multi-site maturation across second-shell buttresses/walls, **multi-decoy counter-selection** (bare + `Asn->Gln` + competing glycoforms), and **kinetic `k_off` chase**; ship **tagless / cleavable SUMO-His** unless N/C `His6` passes 3-oracle apo checks without domain brushing.

## 4. Top Multivalent Mistakes Never to Repeat
*(Full evidence & fixes in [`../binder-design/references/anti_patterns.md`](../binder-design/references/anti_patterns.md) Bucket 7 — `S1-09`, `S2-11`, `W10-15`, `W10-16`, `W10-17`, `W11-02`, `W11-22`, `W11-35`, `W11-39`, `W11-66`, `W11-67`)*
- [ ] Never run `M2`-first linear `15+ aa` spans (`56 Å` gap caused `N523` swing & `apo_c = 78–96`).
- [ ] Never break internal loops on BOTH `M1` and `M2` (creates two disconnected chains).
- [ ] Never leave `M2` un-attenuated (`< -9 kcal/mol` -> `052_R0` `bare = 0.38` Anchor-Dominance Trap).
- [ ] Never omit split-column `'-'` insertion inside host homolog MSAs for Domain Insertion.
- [ ] Never trust `411..726` truncated `CTLD` hinges (`13–18.6 Å`) or un-cleaved `His6` tails (`tag_c = 39–52`).
