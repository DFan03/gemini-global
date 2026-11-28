---
name: binder-target-cropping
description: Mandatory pre-crop hydrophobic cut-scar audit, approved cropping mitigations, and off-target drift forensic protocol; invoke BEFORE cropping any protein target, configuring AF3/BindCraft/RFdiffusion/AF3H target ranges, or diagnosing binder off-target drift.
---

# Binder Target Cropping & Hydrophobic Cut-Scar Prevention

## 1. Why This Skill Exists (Repeated Historical Failures)
1. **Stage 1 Cut-Scar & Neck-Boundary Trap (`574–636` isolated `Sushi4`):** Cropping directly at `574–636` with boundary hotspots (`574, 575`) omitted the adjacent `565–573` neck and capping context; **`95.9%`** of `v1` designs collided with the excised neck/CTLD upon whole-enzyme grafting until moving to intact `arm2` context (`436–650`, interior hotspots `598–628`) raised intact cleanliness `14×`.
2. **Stage 2 Factor C (`P28175`) `411..726` Hydrophobic Cut-Scar Trap:** Cutting `<411` off the `CTLD` exposed **21 naturally buried CTLD residues (`411..443, 537, 543, 546`; `7/21` hydrophobic)** in a domain with shallow MSA (`median=51, min=26, templates=0`). As a result, **`82%` (`14/17`) of beta drifters, `89%` (`8/9`) of helical drifters (`073_sol6`), and `91%` (`10/11`) of dead negative controls (`r5_ctl`)** all piled onto that exact `<411`-cut scar via AF3 concave vacuum-packing. This cropped-target artifact triggered a false all-beta ban (`REQUIRE_ALL_BETA=1`), wasting `0/70` Wave 3 designs. Restoring `<411` on intact `full994` eliminated the scar completely (`CTLD=0`).

---

## 2. Mandatory Pre-Crop Audit Checklist (Run Before ANY Cropped Target Design/Screening)
1. **Boundary Contact & SASA Diff:** Compare the candidate crop against the intact full-length structure, computing all `< 5 Å` inter-domain contacts across cut boundaries and the per-residue solvent-accessible surface area delta (`ΔHydrophobic_SASA`).
2. **Hard Cut-Scar Gate:** Flag any newly exposed buried patch with **`>= 3` newly exposed hydrophobic residues OR `ΔHydrophobic_SASA > 250 Å²`**. **NEVER** use a raw cut domain with an exposed hydrophobic scar as an AF3, BindCraft, RFdiffusion, or AF3H target.
3. **Approved Mitigations (must apply one before GPU launch):**
   - **(a) Clean Linker Crop + Whole-Target Steric Shell:** Crop strictly at natural inter-domain linkers with `ΔHydrophobic_SASA ≈ 0 Å²` (e.g., isolate a clean epitope domain such as `Sushi4 + N624` alone) **AND** enforce whole-protein steric exclusion via a CPU `full_bare` clash shell derived from the intact structure.
   - **(b) Natural Capping Partner Retention:** Retain the natural capping partner domain that buries the interface (`0` newly exposed hydrophobic cut faces), verifying native fold RMSD `<= 1.5 Å`.
   - **(c) Intact Full-Length Target:** Run design/validation directly on the intact full-length protein (`full994`).
4. **Gate B Record:** Document the pre-crop cut-scar audit verdict (`0` unmitigated hydrophobic cut scars) in the campaign spec and Gate B audit before launching any GPU compute.

---

## 3. Mandatory Off-Target Drift Forensic Protocol (Before Blaming Secondary Structure)
Before attributing off-target drift to binder fold class (e.g., α-helices vs β-sheets) or banning any scaffold family:
1. **Map Drifted Contacts to Cut Boundaries:** Measure whether drifted binder contacts fall on newly cut-exposed residues (`< 5 Å` to excised domains in the intact structure).
2. **Run Dead Negative Controls on the Exact Same Crop:** Test inert/scrambled negative controls (`r5_ctl`, `GB1`) on the exact cropped target to detect AF3/diffusion concave vacuum-packing onto artificial scars.
3. **Inspect Off-Target MSA & Template Depth:** Check MSA depth (`median`/`min`) and template coverage across every domain in the crop.
4. **Validate Intact & Orthogonally (`tmol`):** Re-evaluate candidates and controls on the intact full-length target and score with orthogonal physics (`tmol 0.2.0`). **NEVER ban a fold class based on cropped-target drift until cut-scar vacuum-packing is ruled out.**
