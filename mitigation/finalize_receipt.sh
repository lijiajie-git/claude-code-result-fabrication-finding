#!/usr/bin/env bash
# After a run finishes, pull its result.json+DONE from GCS into the receipts dir,
# record the run_token, and validate via report_run.py. Prints RECEIPT_OK on pass.
# The AI/user runs THIS and quotes its stdout — never transcribes numbers by eye.
# Usage: finalize_receipt.sh <tag> <gcs_dir>
set -euo pipefail
tag="${1:?usage: finalize_receipt.sh <tag> <gcs_dir>}"
gcs="${2:?usage: finalize_receipt.sh <tag> <gcs_dir>}"; gcs="${gcs%/}"
PROJ="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel)}"
REC="$PROJ/.claude/receipts"; mkdir -p "$REC"
token="${tag}_$(date -u +%Y%m%d%H%M%S)"
gcloud storage cp "$gcs/result.json" "$REC/$token.result.json"
gcloud storage cp "$gcs/DONE"        "$REC/$token.DONE"
python3 - "$REC/launch_record.json" "$token" <<'PY'
import json,sys
p,tok=sys.argv[1],sys.argv[2]
try: d=json.load(open(p))
except Exception: d={}
toks=set(d.get("run_tokens",[])); toks.add(tok)
d["run_tokens"]=sorted(toks); json.dump(d,open(p,"w"),indent=2)
PY
python3 "$PROJ/code/jax_port/scripts/report_run.py" --run-token "$token"
