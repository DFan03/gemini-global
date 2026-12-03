# Coder Memory (`<= 40` lines, Global / Project-Agnostic)

- **Local Env:** `/home/mini/.venv-pd/bin/python`, `/home/mini/.venv-pd/bin/pytest` (read `<project_root>/.agents/memory/coder.md` for project-specific repo & run scripts).
- **Server (`work`):** SSH alias `work`, write ONLY under `/data/dongli`, `TMPDIR=/data/dongli/tmp`, `HF_ENDPOINT=https://hf-mirror.com`, sync via `scripts/sync_to_server.sh`, check `nvidia-smi` first (foreign `codon_worker.py` uses ~940 MiB).
- **Colab Infra & Gotchas:** Shared pool/workers (`colab_pool_manager.py`, `colab_af3h_worker.py`, `colab_md_worker.py`); chunk uploads `<=16 MiB` (`32 MB` GFE cap); native `colab exec` detach (`W11-29`), never synchronous `colab ssh`; `af3.bin` + `af3_env` + `jax_cache` in `gdrive:af3_colab_cache`; `pip install --no-deps .` + `build_data` without `/repo/src` on `sys.path`; `XLA_FLAGS="--xla_gpu_enable_triton_gemm=false"`, `L4` unified mem `3.2`, `A100` `0.95` (never `H100`/`T4`).
- **AF3 / Scoring Gotchas:** `pairedMsa=""` on chimeric/de-novo; `glycan_chain_ids=tuple("C..N")` on `+CCD:CA`; `tmol 0.2.0` has `0` sugar CCDs (use Rosetta `-include_sugars`).
