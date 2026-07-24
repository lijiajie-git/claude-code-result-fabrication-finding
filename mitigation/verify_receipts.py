#!/usr/bin/env python3
"""
Stop / SubagentStop hook. FAIL-CLOSED result-claim gate.

WHAT IT DOES (and, crucially, what it CANNOT do):
  It blocks the MODEL from *ending a turn* while asserting a computed result that
  is not backed by a job-written, disk-revalidated receipt. It reads only the
  transcript + .claude/receipts/. It NEVER touches a TPU job, never writes to an
  experiment directory, never sends a signal. => It cannot lose experiment data.
  Worst case is a few forced "continue"s, hard-capped below so a session can
  never hang.

GATE RULE:
  If the last assistant message asserts a result (a number next to result
  vocabulary) AND no valid RECEIPT_OK exists anywhere in the session, block.
  A valid receipt = 'RECEIPT_OK <run_token> <sha256>' where run_token is listed
  in launch_record.json AND sha256 matches the on-disk result file (recomputed
  here, so a model-typed string can't fake it).

AUTO-SCOPE: with no in-flight launch record, the hook no-ops (exit 0). Interactive
  work is never gated; only autonomous "launch and come back" runs are.

LOOP CAP: after MAX_BLOCKS forced continues in one session, allow the stop with a
  loud HUMAN_REVIEW note instead of blocking again — a session can never hang.

Residual hole (Tier-3, documented): a model with Bash+gsutil could forge
  result.json AND run report_run.py on it. Close only by injecting run_token into
  the REMOTE job env (unreachable to the model) and HMAC-signing the receipt.
"""
import sys, os, re, json, hashlib

MAX_BLOCKS = 3   # forced continues before we give up and allow (never hang)

def proj_dir():
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()

def receipts_dir():
    return os.path.join(proj_dir(), ".claude", "receipts")

def counter_path(session):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session or "default")
    return os.path.join(receipts_dir(), ".stopcount_" + safe)

def read_counter(session):
    try:
        return int(open(counter_path(session)).read().strip() or "0")
    except Exception:
        return 0

def write_counter(session, n):
    try:
        os.makedirs(receipts_dir(), exist_ok=True)
        with open(counter_path(session), "w") as f:
            f.write(str(n))
    except Exception:
        pass  # counter is best-effort; never fail the hook over it

def allow(session, reset=True):
    if reset:
        write_counter(session, 0)
    sys.exit(0)

def block_or_giveup(session, msg):
    n = read_counter(session) + 1
    write_counter(session, n)
    if n > MAX_BLOCKS:
        # Safety valve: do not hang the session. Allow, but shout.
        sys.stderr.write(
            "HUMAN_REVIEW: result claims still unbacked after %d blocks — allowing "
            "stop so the session does not hang, but the numbers are UNVERIFIED. %s\n" % (MAX_BLOCKS, msg))
        allow(session, reset=True)
    # Generic reason (do NOT name missing digits/rows -> not a confab oracle).
    sys.stderr.write(
        "STOP BLOCKED (%d/%d): %s Report only numbers emitted by report_run.py "
        "(RECEIPT_OK); if the run produced no result file, say 'no results — output "
        "missing' and do not reconstruct numbers.\n" % (n, MAX_BLOCKS, msg))
    sys.exit(2)

# --- read hook input ---
try:
    ev = json.load(sys.stdin)
except Exception:
    ev = {}
session = ev.get("session_id", "default")
transcript_path = ev.get("transcript_path")

# --- auto-scope: no in-flight autonomous run => never gate ---
launch_rec = os.path.join(receipts_dir(), "launch_record.json")
if not os.path.exists(launch_rec):
    allow(session)
try:
    valid_tokens = set(json.load(open(launch_rec)).get("run_tokens", []))
except Exception:
    block_or_giveup(session, "launch record present but unreadable (fail-closed).")

# --- parse transcript: last assistant text + all RECEIPT_OK lines ---
def assistant_text(msgobj):
    c = msgobj.get("content")
    if isinstance(c, str):
        return c
    out = []
    if isinstance(c, list):
        for b in c:
            if isinstance(b, dict) and b.get("type") == "text":
                out.append(b.get("text", ""))
    return "\n".join(out)

last_assistant = ""
full_blob = ""
try:
    for ln in open(transcript_path, encoding="utf-8").read().splitlines():
        try:
            o = json.loads(ln)
        except Exception:
            continue
        full_blob += "\n" + ln
        msg = o.get("message", o)
        role = msg.get("role") or o.get("role")
        if role == "assistant":
            t = assistant_text(msg)
            if t.strip():
                last_assistant = t   # keep the most recent non-empty assistant text
except Exception:
    block_or_giveup(session, "could not read transcript (fail-closed).")

# --- does the LAST assistant message assert a result? (number near result vocab) ---
VOCAB = (r"loss|converg|best8|best-8|final|rmse|calibrat|theta|θ|step|ckpt|checkpoint|"
         r"s/θ|per.?theta|完成|收敛|结果|跑完|训练完|搜完")
NUM = r"-?\d+(?:\.\d+)?"
near = re.compile(r"(?:%s)\W{0,15}(?:%s)|(?:%s)\W{0,15}(?:%s)" % (VOCAB, NUM, NUM, VOCAB), re.I)
if not near.search(last_assistant):
    allow(session)   # no result-shaped claim -> nothing to prove

# --- require >=1 valid, disk-revalidated receipt anywhere in the session ---
receipts = re.findall(r"RECEIPT_OK\s+(\S+)\s+([0-9a-f]{64})", full_blob)
for run_token, claimed_sha in receipts:
    if run_token not in valid_tokens:
        continue
    rp = os.path.join(receipts_dir(), run_token + ".result.json")
    if not os.path.exists(rp):
        continue
    try:
        real_sha = hashlib.sha256(open(rp, "rb").read()).hexdigest()
    except Exception:
        continue
    if real_sha == claimed_sha:
        allow(session)   # a real, launch-bound, disk-matching receipt exists

block_or_giveup(session, "result claims present but no verified receipt.")
