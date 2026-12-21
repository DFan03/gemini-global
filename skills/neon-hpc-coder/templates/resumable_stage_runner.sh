#!/usr/bin/env bash
# Reusable Stage-Resumable HPC Runner Template (Neon · ~/.gemini/skills/neon-hpc-coder/)
# Enforces UTC timestamps, /data/dongli/tmp isolation, nvidia-smi foreign-process guard,
# NUMA taskset + flock -s concurrency, .done_<stage> checkpoints, and pd_watch timings.tsv.
#
# Usage on `work` (after syncing via `python3 scripts/ops.py sync-server`):
#   Dry run (requires no full-run sign-off, halts after verification):
#     MODE=dryrun setsid nohup bash /data/dongli/protein-design/scripts/design/run_<campaign>.sh \
#       > /data/dongli/logs/<campaign>_dryrun.log 2>&1 < /dev/null &
#   Full run (ONLY after explicit user approval of passed dry run):
#     MODE=big USER_APPROVED=1 setsid nohup bash /data/dongli/protein-design/scripts/design/run_<campaign>.sh \
#       > /data/dongli/logs/<campaign>_big.log 2>&1 < /dev/null &

set -euo pipefail
export TZ=UTC
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
export TMPDIR="/data/dongli/tmp"
export HF_HOME="/data/dongli/hf_cache"
export HF_ENDPOINT="https://hf-mirror.com"

CAMPAIGN="${CAMPAIGN:-target_v1}"
MODE="${MODE:-dryrun}"
SEED="${SEED:-0}"
DATE_UTC="${DATE_UTC:-$(date -u +%F)}"
RUN="${RUN:-/data/dongli/pd/runs/${DATE_UTC}_${CAMPAIGN}_${MODE}}"
REPO_DIR="/data/dongli/protein-design"
ENV_ROOT="/data/dongli/miniforge3/envs"
STATE_DIR="/data/dongli/tmp/pd_watch"
GPU_LOCK="/data/dongli/tmp/${CAMPAIGN}_gpu.lock"

# NUMA Node 0 affinity (GPU-local cores on dual-socket Xeon 8558P)
TS="${TS:-taskset -c 0-47,96-143}"
ALLOW_FOREIGN_MAX_MIB="${ALLOW_FOREIGN_MAX_MIB:-0}"

if [[ "$MODE" == "dryrun" ]]; then
  NSHARDS="${NSHARDS:-2}"
  PER_SHARD="${PER_SHARD:-10}"
  WORKERS="${WORKERS:-2}"
elif [[ "$MODE" == "big" ]]; then
  if [[ "${USER_APPROVED:-0}" != "1" ]]; then
    echo "[$(date -u +%FT%TZ)] ABORT: MODE=big requires USER_APPROVED=1 after dry-run review." >&2
    exit 2
  fi
  NSHARDS="${NSHARDS:-24}"
  PER_SHARD="${PER_SHARD:-50}"
  WORKERS="${WORKERS:-4}"
else
  echo "[$(date -u +%FT%TZ)] ABORT: unsupported MODE='${MODE}' (expected dryrun or big)." >&2
  exit 2
fi

mkdir -p "$RUN" /data/dongli/logs /data/dongli/tmp "$STATE_DIR"

TIMINGS="$RUN/timings.tsv"
if [[ ! -f "$TIMINGS" ]]; then
  printf "stage\tstart_utc\tend_utc\twall_sec\n" > "$TIMINGS"
fi

log() {
  printf "[%s] [%s:%s] %s\n" "$(date -u +%FT%TZ)" "$CAMPAIGN" "$MODE" "$*"
}

write_watch_state() {
  local stg="$1" msg="$2"
  local tmp="${STATE_DIR}/${CAMPAIGN}_${MODE}.status.$$"
  printf "%s\t%s\t%s\n" "$(date -u +%FT%TZ)" "$stg" "$msg" > "$tmp"
  mv -f "$tmp" "${STATE_DIR}/${CAMPAIGN}_${MODE}.status"
}

check_gpu_clean() {
  local me foreign_mib=0 foreign_list="" pid mib owner
  me="$(id -un)"
  while IFS=',' read -r pid mib; do
    pid="${pid// /}"
    mib="${mib// /}"
    [[ "$pid" =~ ^[0-9]+$ ]] || continue
    owner="$(ps -o user= -p "$pid" 2>/dev/null | tr -d ' ' || true)"
    [[ -n "$owner" && "$owner" != "$me" ]] || continue
    [[ "$mib" =~ ^[0-9]+$ ]] || mib=0
    foreign_mib=$((foreign_mib + mib))
    foreign_list="${foreign_list:+${foreign_list},}${pid}(${owner}:${mib}MiB)"
  done < <(nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader,nounits 2>/dev/null || true)

  if [[ -n "$foreign_list" ]]; then
    if [[ "$ALLOW_FOREIGN_MAX_MIB" -gt 0 && "$foreign_mib" -le "$ALLOW_FOREIGN_MAX_MIB" ]]; then
      log "COEXIST: foreign GPU usage ${foreign_mib} MiB <= ${ALLOW_FOREIGN_MAX_MIB} MiB (${foreign_list})"
    else
      log "ABORT: foreign GPU process detected (${foreign_list}); stop and notify user."
      exit 3
    fi
  fi
}

# Execute a single idempotent pipeline stage guarded by $RUN/.done_<stage>
run_stage() {
  local stage_name="$1"
  local needs_gpu="$2"
  shift 2
  local done_flag="${RUN}/.done_${stage_name}"

  if [[ -f "$done_flag" ]]; then
    log "SKIP ${stage_name} (checkpoint exists: ${done_flag})"
    return 0
  fi

  if [[ "$needs_gpu" == "gpu" ]]; then
    check_gpu_clean
  fi

  local t_start_iso t0 t_end_iso t1 wall
  t_start_iso="$(date -u +%FT%TZ)"
  t0="$(date +%s)"
  log "START ${stage_name} (seed=${SEED}, shards=${NSHARDS}x${PER_SHARD}, workers=${WORKERS})"
  write_watch_state "$stage_name" "RUNNING"

  if [[ "$needs_gpu" == "gpu" ]]; then
    flock -s "$GPU_LOCK" $TS "$@"
  else
    $TS "$@"
  fi

  t_end_iso="$(date -u +%FT%TZ)"
  t1="$(date +%s)"
  wall=$((t1 - t0))
  printf "%s\t%s\t%s\t%d\n" "$stage_name" "$t_start_iso" "$t_end_iso" "$wall" >> "$TIMINGS"
  touch "$done_flag"
  write_watch_state "$stage_name" "DONE (${wall}s)"
  log "DONE ${stage_name} in ${wall}s"
}

# --- Example Stage Wiring (replace commands with campaign entrypoints) ---
# run_stage "stage1_prep"   "cpu" "${ENV_ROOT}/torch/bin/python" "${REPO_DIR}/scripts/design/${CAMPAIGN}.py" prep --run "$RUN" --seed "$SEED"
# run_stage "stage2_gen"    "gpu" "${ENV_ROOT}/rfd4/bin/python"  "${REPO_DIR}/scripts/design/${CAMPAIGN}.py" gen  --run "$RUN" --n-shards "$NSHARDS" --per-shard "$PER_SHARD" --seed "$SEED"
# run_stage "stage3_filter" "cpu" "${ENV_ROOT}/torch/bin/python" "${REPO_DIR}/scripts/design/${CAMPAIGN}.py" filter --run "$RUN"
# run_stage "stage4_mpnn"   "gpu" "${ENV_ROOT}/mpnn/bin/python"  "${REPO_DIR}/scripts/design/${CAMPAIGN}.py" mpnn --run "$RUN" --seed "$SEED"
# run_stage "stage5_score"  "cpu" "${ENV_ROOT}/torch/bin/python" "${REPO_DIR}/scripts/design/${CAMPAIGN}.py" score --run "$RUN"

touch "${RUN}/.done_all"
log "PIPELINE COMPLETE: ${RUN} (mode=${MODE})"
