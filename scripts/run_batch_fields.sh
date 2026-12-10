#!/usr/bin/env bash
set -euo pipefail
# 多场次批跑入口：逐个夹具子目录跑帽内（单场路径不偷换），
# 原始退出记录落到该批自己的 OUTDIR，批次之间互不改写。
# 听边裁定（全灭/剔坏留好）由 harness/batch_policy.py 在本脚本产物之上做。
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LIST="${1:-$ROOT/data/fixtures/batch_two_good_one_bad}"
OUTDIR="${2:-$ROOT/data/runs/batch/$(basename "$LIST")}"
mkdir -p "$OUTDIR"
: > "$OUTDIR/batch_trace.txt"
if [[ -d "$LIST" ]]; then
  for d in "$LIST"/*; do
    [[ -d "$d" ]] || continue
    name="$(basename "$d")"
    set +e
    "$ROOT/scripts/run_cap_check.sh" "$d" "$OUTDIR/${name}.csv" >>"$OUTDIR/batch_trace.txt" 2>&1
    code=$?
    set -e
    echo "EXIT_${name}=${code}" >>"$OUTDIR/batch_trace.txt"
  done
fi
echo "BATCH_DONE list=$LIST outdir=$OUTDIR"
