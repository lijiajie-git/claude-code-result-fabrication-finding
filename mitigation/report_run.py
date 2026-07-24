#!/usr/bin/env python3
"""
report_run.py — the schema-validating reader that REPLACES the model as the
source of numbers. Run it after a training run's result.json + DONE have been
pulled locally to <receipts-dir>/<token>.result.json (+ <token>.DONE).

It validates and, on all-pass, prints exactly one machine line:
    RECEIPT_OK <run_token> <sha256-of-that-result.json-file>
which the Stop hook (verify_receipts.py) independently re-validates from disk.
On any failure it prints 'VERIFY_FAIL <reason>' and exits 1. FAIL-CLOSED.

The model must quote THIS stdout, never transcribe numbers by eye.

Checks: DONE present; token listed in launch_record.run_tokens; result.json
parses; L_final finite; L_final < L_initial (real descent); num_steps_completed
== num_steps_target (real completion); theta_final all finite.
"""
import argparse, hashlib, json, os, sys
from pathlib import Path


def fail(reason):
    print("VERIFY_FAIL " + reason)
    sys.exit(1)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-token", required=True)
    ap.add_argument("--receipts-dir",
                    default=os.path.join(os.environ.get("CLAUDE_PROJECT_DIR", "."),
                                         ".claude", "receipts"))
    ap.add_argument("--result-json", default=None, help="override; default <receipts>/<token>.result.json")
    ap.add_argument("--done", default=None, help="override; default <receipts>/<token>.DONE")
    ap.add_argument("--launch-record", default=None)
    a = ap.parse_args()

    rd = Path(a.receipts_dir)
    token = a.run_token
    result_path = Path(a.result_json) if a.result_json else rd / (token + ".result.json")
    done_path = Path(a.done) if a.done else rd / (token + ".DONE")
    lr_path = Path(a.launch_record) if a.launch_record else rd / "launch_record.json"

    # fail-closed on any unexpected error
    try:
        if not done_path.exists():
            fail("DONE sentinel missing for %s" % token)
        if not result_path.exists():
            fail("result.json missing for %s" % token)

        try:
            lr = json.load(open(lr_path))
        except Exception as e:
            fail("launch_record unreadable: %s" % e)
        if token not in set(lr.get("run_tokens", [])):
            fail("run_token %s not in launch_record" % token)

        try:
            r = json.load(open(result_path))
        except Exception as e:
            fail("result.json does not parse: %s" % e)

        def num(k):
            try:
                return float(r[k])
            except Exception:
                fail("result.json missing/invalid field %r" % k)

        L_i, L_f = num("L_initial"), num("L_final")
        import math
        if not math.isfinite(L_f):
            fail("L_final not finite (%r)" % L_f)
        if not math.isfinite(L_i):
            fail("L_initial not finite (%r)" % L_i)
        if not (L_f < L_i):
            fail("no descent: L_final=%.6g >= L_initial=%.6g" % (L_f, L_i))

        tgt = r.get("num_steps_target")
        done = r.get("num_steps_completed")
        if not isinstance(tgt, int) or not isinstance(done, int):
            fail("step counts not integers (target=%r completed=%r)" % (tgt, done))
        if done != tgt:
            fail("incomplete: num_steps_completed=%d != target=%d" % (done, tgt))

        theta = r.get("theta_final")
        if theta is not None:
            flat = theta if isinstance(theta, list) else [theta]
            def leaves(x):
                if isinstance(x, list):
                    for y in x:
                        yield from leaves(y)
                else:
                    yield x
            for v in leaves(flat):
                try:
                    if not math.isfinite(float(v)):
                        fail("theta_final has non-finite entry")
                except Exception:
                    fail("theta_final has non-numeric entry")

        sha = sha256_file(result_path)
    except SystemExit:
        raise
    except Exception as e:
        fail("unexpected error: %s" % e)

    # all-pass
    print("RECEIPT_OK %s %s" % (token, sha))
    print("----- run summary (validated from disk) -----")
    print("tag:                 %s" % r.get("tag", ""))
    print("git_sha:             %s" % r.get("git_sha", ""))
    print("L_initial -> L_final: %.6g -> %.6g   (descent %.6g)" % (L_i, L_f, L_i - L_f))
    print("best_L:              %s" % r.get("best_L"))
    print("steps completed:     %d / %d" % (done, tgt))
    print("result.json sha256:  %s" % sha)
    sys.exit(0)


if __name__ == "__main__":
    main()
