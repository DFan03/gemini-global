# Canonical Compute-Node Path & Portability Contract

Applies uniformly across `work`, `cloud`, and every ephemeral paid burst node so scripts, queues, and environments run identically without per-node path hacks.

---

## 1. Canonical Directory Layout

| Category | Canonical Path | Purpose / Notes |
|---|---|---|
| Conda root & envs | `/data/miniforge3/envs/{mtgase_md,af3,rfd4,mpnn}` | Primary Python/CUDA runtime environments |
| Design & modeling tools | `/data/tools/{alphafold3,rfd4_proteina,LigandMPNN,ProteinMPNN}` | Cloned/installed inference toolkits |
| Model weights | `/data/weights/{af3,mpnn}` | Static parameter checkpoints |
| HuggingFace cache | `/data/cache/hf` | Canonical `HF_HOME` on `cloud` and burst nodes |
| Compatibility symlink | `/data/dongli/hf_cache -> /data/cache/hf` | **Mandatory** on every node so `work`-style paths resolve identically |
| Scratch / temp | `/data/tmp` (or `/data/dongli/tmp` on `work`) | Set `TMPDIR` here, never on small `/` root |

> **Storage Rule on Burst Nodes:** Always probe `df -PB1` (excluding `tmpfs`, `devtmpfs`, `overlay`, `squashfs`, `proc`, `sysfs`) and ensure `/data` resides on (or symlinks to) the largest attached data volume before transferring any stack.

---

## 2. `HF_HOME` Auto-Resolver Order

Scripts and launch wrappers MUST resolve `HF_HOME` in the following order, selecting the first existing, readable directory:

1. `$HF_HOME` (only if explicitly exported and non-empty on disk)
2. `/data/cache/hf` (canonical shared burst / `cloud` cache)
3. `/data/dongli/hf_cache` (canonical `work` path & mandatory burst compatibility symlink)
4. `~/.cache/huggingface` (last-resort user fallback)

Recommended shell helper snippet:
```bash
for cand in "${HF_HOME:-}" "/data/cache/hf" "/data/dongli/hf_cache" "$HOME/.cache/huggingface"; do
  if [ -n "$cand" ] && [ -d "$cand" ]; then
    export HF_HOME="$cand"
    break
  fi
done
```

---

## 3. Zero Broken Symlinks & `-L`/`-h` Dereferencing Contract

HuggingFace Hub (`snapshots/<rev>/... -> ../../blobs/<sha256>`) and Xet caches rely heavily on relative symlinks. Partial copies or root-path remapping without dereferencing create dangling symlinks that crash inference mid-run.

1. **Always dereference when transferring caches/artifacts:**
   - `tar`: pass **`-h` / `--dereference`** (`tar -chf - -C <parent> <dir> | zstd -T4 -1 | ssh ...`)
   - `rsync`: pass **`-L` / `--copy-links`** (`rsync -aL ...`)
2. **Mandatory Pre-Flight Symlink Gate:**
   ```bash
   find /data/cache/hf /data/dongli/hf_cache /data/tools /data/weights /data/miniforge3/envs -xtype l
   ```
   Output MUST be **empty (`0` broken symlinks)**. Any non-zero broken-symlink count is a hard bootstrap failure.

---

## 4. Staged Transfer Waves & LAN Acceleration

To enable **Zero-Idle Backfill** on paid burst GPUs:

| Wave | Stack(s) | Typical Time | Paths Transferred |
|---|---|---|---|
| **Wave-1** | `md` | ~30 s | `/data/miniforge3/envs/mtgase_md` |
| **Wave-2A** | `af3` | ~45 s | `/data/miniforge3/envs/af3`, `/data/tools/alphafold3`, `/data/weights/af3` |
| **Wave-2B** | `rfd4`, `mpnn`, `hf` | ~105 s | `/data/miniforge3/envs/{rfd4,mpnn}`, `/data/tools/{rfd4_proteina,LigandMPNN,ProteinMPNN}`, `/data/weights/mpnn`, `/data/cache/hf` |

- **Zero-Idle Backfill:** Dispatch pre-audited MD jobs the instant Wave-1 completes while Wave-2A/2B stream in parallel.
- **Same-Provider Private LAN IP:** Auto-probe private RFC1918 interfaces (`10.x.x.x` preferred, then `172.16-31.x.x`, `192.168.x.x`) on the burst node for reachability from `seed-host` before falling back to public WAN.

---

## 5. Bidirectional SSH, `sshd`, and Live `rsync` Contract

Before declaring any burst node ready for GPU work:

1. **Passwordless key auth (`prd-ai -> burst`)** verified via `ssh -o BatchMode=yes`.
2. **`work` public key installed** on `burst:~/.ssh/authorized_keys` (deduplicated, `chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys`).
3. **Idempotent SSH config block** written to BOTH `prd-ai:~/.ssh/config` and `work:~/.ssh/config`:
   ```sshconfig
   Host <alias>
       HostName <hostname>
       User <user>
       Port <port>
       IdentitiesOnly yes
       ConnectTimeout 15
       ServerAliveInterval 30
   ```
4. **`sshd` concurrency guard:** `MaxStartups 100:30:200` configured on `burst` so parallel SSH/rsync workers never hit connection-drop throttling.
5. **Live 1-file `rsync` round-trip test:** Both `prd-ai -> burst` and `work <- burst` verified byte-for-byte with a temporary probe file before registering the node in `fleet_registry.json`.
