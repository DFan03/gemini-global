# Colab Operations Runbook (Verified Source of Truth)

**Last verified:** 2026-12-17T08:48Z UTC | **Zero secrets/tokens/API keys allowed in this file.**

---

## 1. Hard Fleet Rules (Never Violate)

- **ZERO `H100` anywhere:** Waste of CU (`0/66` allocated anyway). Never include `H100` in priority or alloc lists.
- **ZERO `TPU v5e-1` (`V5E1`):** Gives no real gain. Retry **`V6E1` (`TPU v6e-1`) ONLY**.
- **ZERO `T4` kept long-term:** Unconditionally replace `T4 -> G4/L4/A100` whenever `pending > 0`.
- **NO `L40S` on Colab:** Does not exist (`eligibleGpus = ["H100", "G4", "A100", "L4", "T4"]`).
- **NO biomolecular MD on TPU:** OpenMM/GROMACS/AMBER lack TPU backends; run MD strictly on `G4 -> A100 -> L4` (NEVER `T4`).
- **Target Fleet Shape (Queue-Driven, NO burn floor):** Size the fleet strictly to queued, spec-justified work (NO minimum CU/day burn floor — retired `2026-11-30`). Default Colab waterfall is `G4 -> A100` (with 4× RTX 4090 cloud node online); under explicit `MAX SPEED` directive, `1× G4/A100 + 4× L4` (`17.48–20.52 CU/hr`), **Expand-First, Upgrade-Only-At-Cap**, opportunistic `G4`-only upgrades when stock opens, and **`PI Time > CUs`** (`--keep-vms-on-exit`, `auto_stop_on_idle=False` — NEVER auto-close live VMs, especially rare `G4`!).

---

## 2. Verified Hardware Performance, VRAM & CU/hr Table

| Accelerator | Arch / VRAM / HBM | Rate (`CU/hr`) | Verified MD Speed & Cost | Verified AF3 / AF3H Speed & Scope | Policy & Exclusions |
|---|---|---:|---|---|---|
| **`G4`** (`RTX PRO 6000 Blackwell`) | `sm_120`, `95.59 GB` | `~11.20` | `1,388.39 ns/day` (`4 fs`) / `779.66 ns/day` (`2 fs`) on `46.5k` TIP3P; **`276.2–285 ns/day`** measured on `202,219`-atom OPC `3.0 fs` HMR (`~4.3h` for `50 ns`, `OpenMM 8.6.1`) | **EXCLUDED** from AF3 `3.0.1` (`jaxlib==0.4.34` + `jax-triton==0.2.0` abort on `sm_120`) | **MD-ONLY flagship.** Never auto-stop; exclude from AF3 in `colab_pool_manager.py`. |
| **`A100`** | Ampere `sm_80`, `40 GB` | `8.16` | `~93–97 ns/day` (`~197k` OPC `3 fs` `work` ref -> `~12–13h` for `50 ns`) | `~33.5 s/step` (`AF3H`, `~350` tok); handles giant `full994` (`40 GB+`) AF3 cleanly | MD #2 & giant-AF3 flagship. |
| **`L4`** | Ada `AD104`, `22.49 GB` | `2.33` | **`30.3 TFLOPS` FP32** small-box MD advantage; `73.71 ns/day` (`197k` OPC `3 fs` = **`1.32 ns/CU`**, `~16h` for `50 ns`) | `~61–67 s/step` (`AF3H`, `~356–449` tok); best CU efficiency for non-giant AF3 | Best overall `ns/CU` & `AF3/CU` (strong small-box MD ROI). Excluded from giant `full994` (`40 GB+`) AF3 jobs. |
| **`T4`** | Turing `sm_75`, `15.0 GB` | `1.24` | `27.68 ns/day` (`0.93 ns/CU`) | Very slow (`3.5h+` `AF3H`); requires CC `7.x` XLA flags | **Always replace** (`T4 -> G4/L4/A100`) when `pending > 0`. |
| **`TPU v6e-1`** (`V6E1`) | `32 GB` HBM | TPU | **FORBIDDEN** for MD (no OpenMM/GROMACS/AMBER TPU backend) | Dedicated non-blocking retry/runner (`wave15-tpu-v6e1.service`, every `300s`) for `AF3H` (`<= 1536` tok) | **`V6E1` ONLY** (never `V5E1`). Isolated queue `tpu_running/`. |

---

## 3. Exact Per-Hardware Software & Tool Recipes

### `G4` (`sm_120` Blackwell) OpenMM & AF3 Exclusion
- **OpenMM Setup (`colab_md_worker.py`):** Colab host driver (`580.82.07`) caps at **CUDA `13.0`**. NEVER install unbounded CUDA (`13.5.x` throws `CUDA_ERROR_UNSUPPORTED_PTX_VERSION (222)`).
  - Conda-forge pins: **`openmm>=8.4`** (`8.6.1`) + **`cuda-version>=12.8,<13.1`** (`pdbfixer`, `scipy`, `numpy`, `pip`).
  - Pip fallback: `openmm[cuda13]>=8.4` + **`nvidia-cuda-nvrtc>=13.0,<13.1`**.
  - Pre-built cache: `gdrive:af3_colab_cache/openmm_cuda_env_sm120.tar.zst` (standard GPUs use `openmm_cuda_env.tar.zst`).
- **AF3 `3.0.1` Exclusion:** `jaxlib==0.4.34` + `jax-triton==0.2.0` crash on `sm_120` even after `ptxas 12.9.86` upgrade (`AccelerateMatmul.cpp` Triton error & XLA `bf16->f16` LLVM error). `colab_pool_manager.py` strictly routes `af3_validate`/`af3h` away from `G4`.

### `T4` (Compute Capability `7.x`) AF3 / AF3H Setup (`colab_af3h_worker.py`)
- Triton/cuDNN flash attention fails on CC `7.5`. Pass:
  - `--xla_gpu_disable_passes=custom-kernel-fusion-rewriter` / `--xla_disable_hlo_passes=custom-kernel-fusion-rewriter`
  - `--flash_attention_implementation=xla`
  - Plus `XLA_FLAGS="--xla_gpu_enable_triton_gemm=false"` and tight `--buckets=256,384,512,640,768,1024`.

### `TPU v6e-1` (`V6E1`) AF3H Setup (`colab_af3h_tpu_worker.py`, `colab_tpu_v6e1_runner.py`)
- **Packages:** `jax[tpu]` (`0.10.2`) + `libtpu` ONLY (**zero** CUDA/Triton).
- **Model Patch & Runner:** 7-line `af3_tpu/` patch on AF3 `run_alphafold.py` (`lorenzopazienza/af3-cross-platform`) + persistent `AF3TpuHotRunner` with `--flash_attention_implementation=xla`.
- **Env Hygiene:** Strip ALL CUDA/GPU allocator env vars (`XLA_PYTHON_CLIENT_PREALLOCATE`, `TF_FORCE_UNIFIED_MEMORY`, `XLA_CLIENT_MEM_FRACTION`, `CUDA_VISIBLE_DEVICES`).
- **Token Cap & Queue Isolation:** Cap `<= 1536` tokens with `--buckets=256,512,768,1024,1536`; isolate TPU-claimed jobs in `<queue_dir>/tpu_running/` so `colab_pool_manager._reconcile_sessions` never requeues them.

### OpenMM MD Engine Defaults (`colab_md_worker.py`)
- Strictly **`OpenMM` `CUDA` `mixed` precision** (NOT GROMACS): `AMBER ff14SB + GLYCAM_06j-1 + OPC`, `150 mM NaCl`, `300 K`, `1 atm`, `LangevinMiddleIntegrator`, **`3.0 fs` HMR** (`3.0 amu` hydrogen mass repartitioning).

---

## 4. Colab Runtime Survival Protocol (`scripts/colab_runtime_guard.py`) & Upstream Issue `#364`

Every Colab pool manager and worker MUST use **`~/.gemini/skills/colab-secretary/scripts/colab_runtime_guard.py`** (verified `2026-12-17` via `--self-test`):

1. **Zero-`rclone` Google Drive REST Downloader (Upstream `google-colab-cli` Issue `#364`):**
   - Running `rclone` or uploading `.rclone*.conf` onto a Colab runtime triggers **GPU revocation**.
   - **Fix (`mint_drive_access_token` + `build_drive_rest_extract_snippet`):** Refresh the OAuth2 `access_token` locally on `prd-ai`, stage ONLY the short-lived `access_token` (`0o600` JSON) for streaming, `GET https://www.googleapis.com/drive/v3/files/<id>?alt=media` via Python `requests` straight into `tar --zstd -xf - -C /`, and immediately `unlink` the token file in `finally:`.
2. **Dedicated 2nd-Kernel Persistent WebSocket Keepalive (`~133 s` Reaper Prevention):**
   - Google's `/tun/m/` proxy reaps Colab runtimes with `connections == 0` / idle kernels after `~133 s` even when detached GPU workers are running at `100%`.
   - **Fix (`spawn_second_kernel_keepalive` / `KeepaliveManager`):** Clone ONLY the target session into `keepalive_<slot>.json` (`0o600`) with `"kernel_id": null, "session_id": null` (leaving primary `sessions.json` `kernel_id` 100% free), and run `colab --auth=oauth2 --config keepalive_<slot>.json exec -s <session> --timeout 0 -f keepalive_loop.py` (`20 s` heartbeat + `60 s` WebSocket ping -> `connections >= 1, execution_state: busy`). Rotate every **`2700 s`** before the `3600 s` proxy-token expiry.
3. **Ubuntu 24.04 Noble `r2u` Strip + Strict Warmup-Before-Keepalive Ordering:**
   - Bypass the `60–90 s` `r2u.stat.illinois.edu` apt hang via `build_noble_r2u_strip_cmd()`:
     `rm -f /etc/apt/sources.list.d/*r2u* && sed -i '/r2u\.stat\.illinois\.edu/d' /etc/apt/sources.list /etc/apt/sources.list.d/*.list 2>/dev/null; apt-get update -qq && apt-get install -y -qq zstd`
   - **Strict Order (`launch_warmup_then_keepalive`):** Launch Kernel #1 warmup **FIRST**, **THEN** spawn Kernel #2 keepalive.
4. **Strict Ownership Isolation, Serialized Alloc & Read-Only Window Monitor:**
   - Enforce `owned_sessions` prefix/membership isolation (`is_owned_session`) so pools never hijack foreign sessions on shared accounts.
   - Serialize allocations (`<= 1` in-flight via `can_launch_serialized_alloc`) with `COLAB_CLI_ASSIGN_RETRIES=2` (`build_alloc_env`).
   - Use `pop_df_vmlinux_monitor_window` (`ssh -t prd-ai` tailing local status JSON + logs) for live visibility — **ZERO `colab ssh`**, avoiding `HTTP 429`.
5. **Persistent Keep-Warm & One-Time Env Reuse Law (`auto_stop_on_idle=False`):**
   - `assert_persistent_keep_warm(False)`: **NEVER** close a live warmed VM after finishing a job (`PI Time > CUs`).
   - Chain the next job onto the same warmed VM within **`<= 10 s`** reusing `/content/openmm_cuda_env` (`should_reuse_warm_env` -> `0 s` re-setup), and keep the 2nd-kernel WebSocket keepalive running even while `IDLE` (`should_keepalive_run("IDLE") == True`) so warm VMs survive queue gaps until explicitly stopped.

---

## 5. Colab CLI, Error Codes, Services & Paths

- **UI `"idle"` Trap:** Colab UI displays `"idle"` even at `100%` GPU utilization because detached background workers do not use the main interactive kernel. ALWAYS verify via detached health polls (`colab exec`) and pool status JSON — **NEVER run `colab ssh`** (triggers `HTTP 429 Already-active SSH session`).
- **CLI & Transfer Gotchas:**
  - Use `colab exec` (`Popen(..., start_new_session=True, close_fds=True)`) for detached launches; `colab ssh` hangs on open FDs and triggers `HTTP 429 Already-active SSH session`.
  - GFE caps single-PUT `colab upload` at `32 MB` (`128 MiB -> 171 MB` Base64 triggers `SSLEOFError(8)`). Stream large caches via `colab_runtime_guard.py` Drive REST v3 (`?alt=media | tar --zstd`) — NEVER install/run `rclone` on Colab (`Upstream Issue #364`).
- **HTTP / Assignment Error Codes:**
  - **`412` (`TooManyAssignmentsError`):** True dynamic concurrent account cap reached (`4–6` active assignments).
  - **`502 / 503 / 504` or `POST /tun/m/assign` `ReadTimeout`:** Pool out of stock (`pool_shortage` — back off & retry).
  - **`429`:** Burst rate limit (or active SSH session lock).
- **Systemd User Units (`Linger=no`, auto-start on login to `prd-ai`):**
  - `~/.config/systemd/user/<project>-colab-pool.service`: runs `colab_pool_manager.py daemon` (`--keep-vms-on-exit`, `--gpu-priority G4,L4,A100`, `--md-gpu-priority G4,A100,L4`, `--alloc-gpu-tiers G4,A100`, `--upgrade-at-cap`; queue-driven sizing, NO burn floor).
  - `~/.config/systemd/user/<project>-tpu-v6e1.service`: runs `colab_tpu_v6e1_runner.py daemon` (`--keep-vms-on-exit`, `--max-tokens-cap 1536`, `--probe-interval 300`, `V6E1` only).
- **Canonical Project Paths under `/home/prd/protein-design/<project>/` (control plane; heavy runs on `work:/data/dongli/protein-design/<project>/`):**
  - Scripts: `scripts/{colab_pool_manager,colab_md_worker,colab_af3h_worker,colab_af3h_tpu_worker,colab_tpu_v6e1_runner}.py`
  - Status & Ledgers: `logs/colab_pool_status.json`, `logs/tpu_v6e1_status.json`, `logs/colab_cu_ledger.json`, `logs/pool_events.jsonl`
  - Service Logs: `logs/colab_pool.log`, `logs/tpu_v6e1_runner.log`
  - Active Queue: `runs/<wave>/pool_queue/{pending,running,tpu_running,done,failed}/`
