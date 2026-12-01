# Coder Memory (`<= 40` lines)

- **Local Env:** `/home/mini/.venv-pd/bin/python`, `/home/mini/.venv-pd/bin/pytest`, repo `/home/mini/protein-design`.
- **Server (`work`):** SSH alias `work` (never write IP/location), write ONLY under `/data/dongli`, `TMPDIR=/data/dongli/tmp`, `HF_ENDPOINT=https://hf-mirror.com`, sync via `scripts/sync_to_server.sh`, check `nvidia-smi` first (foreign `codon_worker.py` uses ~940 MiB).
- **Key Colab Scripts:** `glyco_binders/scripts/{colab_pool_manager.py,run_wave11_colab_af3h.py,colab_af3h_worker.py,colab_md_worker.py,run_wave15_multivalent_s4lock.py,run_wave15_af3h_multigal.py}`.
- **Colab Gotchas:** Chunk uploads `<=16 MiB` (`32 MB` GFE cap); native `colab exec` detach (`W11-29`), never synchronous `colab ssh`; `af3.bin` + `af3_env` + `jax_cache` in `gdrive:af3_colab_cache`; `pip install --no-deps .` + `build_data` without `/repo/src` on `sys.path`; `XLA_FLAGS="--xla_gpu_enable_triton_gemm=false"`, `L4` unified mem `3.2`, `A100/H100` `0.95`.
- **AF3 / Scoring Gotchas:** `pairedMsa=""` on chimeric/de-novo; `glycan_chain_ids=tuple("C..N")` on `+CCD:CA`; `tmol 0.2.0` has `0` sugar CCDs (use Rosetta `-include_sugars`).
