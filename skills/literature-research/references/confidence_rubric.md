# Literature Evidence-Confidence Rubric (0–100) & Trap Checklist

Scores each literature/patent-derived site or claim before it enters an evidence ledger (`~/.gemini/skills/evidence-map-builder/SKILL.md`).

## Score
- Confidence = Replication (`0–25`) + Assay Rigor (`0–35`) + Structural Directness (`0–25`) + Journal/Penalties (`-45..+15`). `HIGH >= 80`, `MEDIUM 50–79`, `LOW < 50`. (origin: mTGase)
- Assay-Rigor ladder (best to worst): separated Km/kcat on the macromolecular target substrate > small-model substrate plus macromolecular substrate readout > small-model substrate or crude cocktail only > qualitative. (origin: mTGase)
- Penalties: `-15` abstract-only, `-20` unisolated cocktail/crude lysate, `-25` numbering offset / WT mismatch / assay flaw / pending data. (origin: mTGase)
- Tag every `LOW` claim (single-report, abstract-only, cocktail-only, small-model-substrate-only, flawed numbering) as `LOW_CONFIDENCE_TRUST_MD_AF3`: never accept it at face value; require own AF3 + MD separation above WT and against published benchmarks. (origin: mTGase)

## Trap Checklist (check every item before citing a claim)
- Small-model-substrate activity is NOT macromolecular-substrate turnover; check target-substrate conversion/DAR separately. (origin: mTGase)
- Reconcile numbering offsets between UniProt, structure, and construct numbering; confirm the reported WT residue matches the reference structure; confirm source organism/homolog identity. (origin: mTGase)
- Verify attribution: patent assignee/owner, which residue class a reagent actually targets, and which structure entry carries which mutation. (origin: mTGase)
- Check assay pH/buffer against competing side reactions (e.g. deamidation) before treating a pH as neutral. (origin: mTGase)
- Zero-trust aggregated atlas: never cite raw keys of an aggregated summary JSON blindly; screen each for substrate/antibody/offset artifacts, numbering offsets, and mutation-ID mismatches against the reference structure. (origin: mTGase)
